"""Image transformation helpers for OCR and multimodal extraction."""

from __future__ import annotations

import base64
import io
import logging
from dataclasses import dataclass
from typing import Final

from PIL import Image

from local_pulse.shared.image_errors import ImageProcessingError

logger = logging.getLogger(__name__)

DEFAULT_MAX_IMAGE_SIZE_BYTES = 20 * 1024 * 1024
DEFAULT_RESIZE_MAX_DIMENSION = 2048
DEFAULT_JPEG_QUALITY = 85
FALLBACK_JPEG_QUALITY = 60
DEFAULT_QUALITY_STEP = 5


@dataclass(frozen=True)
class ImageCompressionPolicy:
    """Policy that controls iterative JPEG compression."""

    quality_start: int
    quality_min: int
    quality_step: int = DEFAULT_QUALITY_STEP
    target_size_bytes: int | None = None
    max_size_bytes: int = DEFAULT_MAX_IMAGE_SIZE_BYTES
    progressive: bool = False

    def quality_candidates(self) -> list[int]:
        step = max(1, self.quality_step)
        if self.quality_start < self.quality_min:
            return [self.quality_start]

        return list(range(self.quality_start, self.quality_min - 1, -step))


@dataclass(frozen=True)
class ImageTransformer:
    """Transform images for OCR extraction."""

    max_image_size: int = DEFAULT_MAX_IMAGE_SIZE_BYTES
    resize_max_dimension: int = DEFAULT_RESIZE_MAX_DIMENSION
    jpeg_quality: int = DEFAULT_JPEG_QUALITY
    fallback_quality: int = FALLBACK_JPEG_QUALITY

    def default_compression_policy(self) -> ImageCompressionPolicy:
        quality_start = max(self.jpeg_quality, self.fallback_quality)
        quality_min = min(self.jpeg_quality, self.fallback_quality)
        return ImageCompressionPolicy(
            quality_start=quality_start,
            quality_min=quality_min,
            quality_step=max(1, quality_start - quality_min),
            target_size_bytes=self.max_image_size,
            max_size_bytes=self.max_image_size,
        )

    def encode_base64(self, image: Image.Image) -> str:
        """Encode a PIL Image to base64 JPEG string."""
        try:
            prepared = self.prepare_image(image)
            image_bytes = self.compress_to_policy(
                prepared,
                policy=self.default_compression_policy(),
            )

            encoded = base64.b64encode(image_bytes).decode("utf-8")
            logger.info("Encoded image to base64: %s characters", len(encoded))
            return encoded
        except ImageProcessingError:
            raise
        except Exception as exc:
            raise ImageProcessingError(f"Failed to encode image to base64: {exc}") from exc

    def prepare_image(
        self,
        image: Image.Image,
        *,
        resize_max_dimension: int | None = None,
    ) -> Image.Image:
        """Normalize color mode and apply max-dimension resizing."""
        rgb_image = self._ensure_rgb(image)
        target_dimension = resize_max_dimension or self.resize_max_dimension
        return self._resize_if_needed(rgb_image, max_dimension=target_dimension)

    def compress_to_policy(
        self,
        image: Image.Image,
        *,
        policy: ImageCompressionPolicy,
    ) -> bytes:
        """Compress image with iterative quality settings defined by a policy."""
        best_bytes: bytes | None = None
        size_limit: Final[int] = (
            policy.target_size_bytes
            if policy.target_size_bytes is not None
            else policy.max_size_bytes
        )

        for quality in policy.quality_candidates():
            image_bytes = self._serialize_jpeg(
                image,
                quality=quality,
                progressive=policy.progressive,
            )
            best_bytes = image_bytes

            if len(image_bytes) <= size_limit:
                return image_bytes

        if best_bytes is None:
            raise ImageProcessingError("Failed to encode image bytes")

        if len(best_bytes) > policy.max_size_bytes:
            raise ImageProcessingError(
                f"Image too large even after compression: {len(best_bytes)} bytes"
            )

        return best_bytes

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

    def _resize_if_needed(self, image: Image.Image, *, max_dimension: int) -> Image.Image:
        """Resize image if it exceeds the configured max dimension."""
        width, height = image.size
        max_dim = max(width, height)

        if max_dim <= max_dimension:
            return image

        ratio = max_dimension / max_dim
        new_size = (int(width * ratio), int(height * ratio))
        logger.info("Resizing image from %sx%s to %sx%s", width, height, new_size[0], new_size[1])
        return image.resize(new_size, Image.Resampling.LANCZOS)

    def _serialize_jpeg(
        self, image: Image.Image, *, quality: int, progressive: bool = False
    ) -> bytes:
        """Serialize image to JPEG bytes."""
        buffer = io.BytesIO()
        image.save(
            buffer,
            format="JPEG",
            quality=quality,
            optimize=True,
            progressive=progressive,
        )
        return buffer.getvalue()
