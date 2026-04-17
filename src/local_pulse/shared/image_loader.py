"""Image loading utilities for local paths and raw bytes."""

import io
import logging
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from local_pulse.shared.image_errors import ImageLoadError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImageLoader:
    """Load images from file paths or raw byte payloads."""

    def load(self, image_source: str) -> Image.Image:
        """Load an image from a local file path."""
        return self._load_from_path(image_source)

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
