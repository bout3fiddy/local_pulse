"""Image transformation helpers for OCR and multimodal extraction."""

from __future__ import annotations

import base64
import io
import logging
from dataclasses import dataclass

from PIL import Image

from apps.shared.image_errors import ImageProcessingError

logger = logging.getLogger(__name__)

DEFAULT_MAX_IMAGE_SIZE_BYTES = 20 * 1024 * 1024
DEFAULT_RESIZE_MAX_DIMENSION = 2048
DEFAULT_JPEG_QUALITY = 85
FALLBACK_JPEG_QUALITY = 60


@dataclass(frozen=True)
class ImageTransformer:
    """Transform images for OCR extraction."""

    max_image_size: int = DEFAULT_MAX_IMAGE_SIZE_BYTES
    resize_max_dimension: int = DEFAULT_RESIZE_MAX_DIMENSION
    jpeg_quality: int = DEFAULT_JPEG_QUALITY
    fallback_quality: int = FALLBACK_JPEG_QUALITY

    def encode_base64(self, image: Image.Image) -> str:
        """Encode a PIL Image to base64 JPEG string."""
        try:
            rgb_image = self._ensure_rgb(image)
            resized = self._resize_if_needed(rgb_image)
            image_bytes = self._serialize_jpeg(resized, quality=self.jpeg_quality)

            if len(image_bytes) > self.max_image_size:
                logger.warning(
                    "Image size %s exceeds limit %s, re-encoding",
                    len(image_bytes),
                    self.max_image_size,
                )
                image_bytes = self._serialize_jpeg(resized, quality=self.fallback_quality)

            if len(image_bytes) > self.max_image_size:
                raise ImageProcessingError(
                    f"Image too large even after compression: {len(image_bytes)} bytes"
                )

            encoded = base64.b64encode(image_bytes).decode("utf-8")
            logger.info("Encoded image to base64: %s characters", len(encoded))
            return encoded
        except ImageProcessingError:
            raise
        except Exception as exc:
            raise ImageProcessingError(f"Failed to encode image to base64: {exc}") from exc

    def _ensure_rgb(self, image: Image.Image) -> Image.Image:
        """Normalize image into RGB for JPEG encoding."""
        if image.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", image.size, (255, 255, 255))
            if image.mode == "P":
                image = image.convert("RGBA")
            background.paste(image, mask=image.split()[-1] if image.mode == "RGBA" else None)
            return background
        if image.mode != "RGB":
            return image.convert("RGB")
        return image

    def _resize_if_needed(self, image: Image.Image) -> Image.Image:
        """Resize image if it exceeds the configured max dimension."""
        width, height = image.size
        max_dim = max(width, height)

        if max_dim <= self.resize_max_dimension:
            return image

        ratio = self.resize_max_dimension / max_dim
        new_size = (int(width * ratio), int(height * ratio))
        logger.info("Resizing image from %sx%s to %sx%s", width, height, new_size[0], new_size[1])
        return image.resize(new_size, Image.Resampling.LANCZOS)

    def _serialize_jpeg(self, image: Image.Image, *, quality: int) -> bytes:
        """Serialize image to JPEG bytes."""
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue()
