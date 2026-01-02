"""Avatar processing utilities."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from apps.shared.constants import BYTES_IN_KB

AVATAR_MAX_DIMENSION = 512
AVATAR_TARGET_SIZE_BYTES = 200 * BYTES_IN_KB
AVATAR_MAX_SIZE_BYTES = 300 * BYTES_IN_KB
AVATAR_MAX_UPLOAD_BYTES = 5 * BYTES_IN_KB * BYTES_IN_KB
AVATAR_QUALITY_MAX = 90
AVATAR_QUALITY_MIN = 60
AVATAR_QUALITY_STEP = 5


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
        with Image.open(BytesIO(file_bytes)) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")
            image = _center_crop_to_square(image)
            image = _resize_to_max(image, AVATAR_MAX_DIMENSION)
            width, height = image.size
            content = _compress_to_target(image)
    except UnidentifiedImageError as exc:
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


def _resize_to_max(image: Image.Image, max_dimension: int) -> Image.Image:
    width, height = image.size
    if width <= max_dimension and height <= max_dimension:
        return image
    image.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
    return image


def _compress_to_target(image: Image.Image) -> bytes:
    best_bytes: bytes | None = None

    for quality in range(AVATAR_QUALITY_MAX, AVATAR_QUALITY_MIN - 1, -AVATAR_QUALITY_STEP):
        buffer = BytesIO()
        image.save(
            buffer,
            format="JPEG",
            quality=quality,
            optimize=True,
            progressive=True,
        )
        content = buffer.getvalue()
        best_bytes = content
        if len(content) <= AVATAR_TARGET_SIZE_BYTES:
            return content

    if best_bytes is None:
        raise ValueError("Failed to process avatar")

    if len(best_bytes) > AVATAR_MAX_SIZE_BYTES:
        raise ValueError("Avatar exceeds maximum size after compression")

    return best_bytes
