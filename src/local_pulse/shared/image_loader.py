"""Image loading utilities for local paths and remote URLs."""

from __future__ import annotations

import io
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageOps, UnidentifiedImageError

from local_pulse.shared.image_errors import ImageLoadError
from local_pulse.shared.url_validator import URLValidationError, safe_fetch

logger = logging.getLogger(__name__)

DEFAULT_IMAGE_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_REDIRECTS = 3


@dataclass(frozen=True)
class ImageLoader:
    """Load images from URLs or file paths with SSRF protection."""

    timeout: float = DEFAULT_IMAGE_TIMEOUT_SECONDS
    max_redirects: int = DEFAULT_MAX_REDIRECTS
    headers: Mapping[str, str] | None = None

    def load(self, image_source: str) -> Image.Image:
        """Load an image from a URL or file path."""
        if self.is_url(image_source):
            return self._load_from_url(image_source)
        return self._load_from_path(image_source)

    def is_url(self, source: str) -> bool:
        """Return True when source looks like a URL."""
        try:
            parsed = urlparse(source)
        except ValueError:
            # Safe to treat invalid URLs as local paths.
            return False
        return bool(parsed.scheme and parsed.netloc)

    def _load_from_url(self, url: str) -> Image.Image:
        """Load an image from a remote URL."""
        logger.info("Loading image from URL: %s", url[:100])

        try:
            response = safe_fetch(
                url,
                timeout=int(self.timeout),
                max_redirects=self.max_redirects,
                headers=self.headers,
            )
        except URLValidationError as exc:
            logger.warning("SSRF protection blocked URL: %s (%s)", url[:100], exc)
            raise ImageLoadError(f"URL not allowed: {exc}") from exc
        except Exception as exc:
            raise ImageLoadError(f"Failed to download image from URL: {exc}") from exc

        content_type = response.headers.get("content-type", "").lower()
        if content_type and not content_type.startswith("image/"):
            logger.warning("Unexpected content type for image URL: %s", content_type)

        try:
            image = Image.open(io.BytesIO(response.content))
            logger.info("Loaded image: %s %s", image.format, image.size)
            return image
        except Exception as exc:
            raise ImageLoadError(f"Failed to decode image from URL: {exc}") from exc

    def _load_from_path(self, file_path: str) -> Image.Image:
        """Load an image from a local file path."""
        path = Path(file_path)
        logger.info("Loading image from path: %s", path)

        if not path.exists():
            raise ImageLoadError(f"File not found: {path}")
        if not path.is_file():
            raise ImageLoadError(f"Path is not a file: {path}")

        try:
            image = Image.open(path)
            logger.info("Loaded image: %s %s", image.format, image.size)
            return image
        except Exception as exc:
            raise ImageLoadError(f"Failed to open image file: {exc}") from exc

    def load_bytes(self, image_bytes: bytes) -> Image.Image:
        """Load and normalize an image from raw bytes."""
        if not image_bytes:
            raise ImageLoadError("Image payload is empty")

        try:
            image = Image.open(io.BytesIO(image_bytes))
            normalized = ImageOps.exif_transpose(image)
            normalized.load()
            logger.info("Loaded image from bytes: %s %s", normalized.format, normalized.size)
            return normalized
        except UnidentifiedImageError as exc:
            raise ImageLoadError("Unsupported image format") from exc
        except Exception as exc:
            raise ImageLoadError(f"Failed to decode image bytes: {exc}") from exc
