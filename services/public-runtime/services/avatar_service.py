"""Avatar processing utilities."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from local_pulse.shared.constants import BYTES_IN_KB
from local_pulse.shared.image_errors import ImageLoadError, ImageProcessingError
from local_pulse.shared.image_loader import ImageLoader
from local_pulse.shared.image_transformer import ImageCompressionPolicy, ImageTransformer

AVATAR_MAX_DIMENSION = 512
AVATAR_TARGET_SIZE_BYTES = 200 * BYTES_IN_KB
AVATAR_MAX_SIZE_BYTES = 300 * BYTES_IN_KB
AVATAR_MAX_UPLOAD_BYTES = 5 * BYTES_IN_KB * BYTES_IN_KB
AVATAR_QUALITY_MAX = 90
AVATAR_QUALITY_MIN = 60
AVATAR_QUALITY_STEP = 5

_AVATAR_IMAGE_LOADER = ImageLoader()
_AVATAR_IMAGE_TRANSFORMER = ImageTransformer(resize_max_dimension=AVATAR_MAX_DIMENSION)
_AVATAR_COMPRESSION_POLICY = ImageCompressionPolicy(
    quality_start=AVATAR_QUALITY_MAX,
    quality_min=AVATAR_QUALITY_MIN,
    quality_step=AVATAR_QUALITY_STEP,
    target_size_bytes=AVATAR_TARGET_SIZE_BYTES,
    max_size_bytes=AVATAR_MAX_SIZE_BYTES,
    progressive=True,
)


@dataclass(frozen=True)
class AvatarProcessingResult:
    content: bytes
    width: int
    height: int
    size_bytes: int


def validate_avatar_upload(file_bytes: bytes) -> None:
    if not file_bytes:
        raise ValueError("Avatar upload is empty")
    if len(file_bytes) > AVATAR_MAX_UPLOAD_BYTES:
        raise ValueError("Avatar upload exceeds maximum size")


def process_avatar_upload(file_bytes: bytes) -> AvatarProcessingResult:
    validate_avatar_upload(file_bytes)

    try:
        image = _AVATAR_IMAGE_LOADER.load_bytes(file_bytes)
        image = _center_crop_to_square(image)
        image = _AVATAR_IMAGE_TRANSFORMER.prepare_image(
            image,
            resize_max_dimension=AVATAR_MAX_DIMENSION,
        )
        width, height = image.size
        content = _compress_avatar(image)
    except ImageLoadError as exc:
        raise ValueError("Unsupported avatar image format") from exc

    return AvatarProcessingResult(
        content=content,
        width=width,
        height=height,
        size_bytes=len(content),
    )


def _center_crop_to_square(image: Image.Image) -> Image.Image:
    width, height = image.size
    min_side = min(width, height)
    left = (width - min_side) // 2
    top = (height - min_side) // 2
    right = left + min_side
    bottom = top + min_side
    return image.crop((left, top, right, bottom))


def _compress_avatar(image: Image.Image) -> bytes:
    try:
        return _AVATAR_IMAGE_TRANSFORMER.compress_to_policy(
            image,
            policy=_AVATAR_COMPRESSION_POLICY,
        )
    except ImageProcessingError as exc:
        if "too large" in str(exc).lower():
            raise ValueError("Avatar exceeds maximum size after compression") from exc
        raise ValueError("Failed to process avatar") from exc
