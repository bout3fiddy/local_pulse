"""Tests for avatar processing service."""

from io import BytesIO

import pytest
from PIL import Image

from local_pulse.public_runtime.services.avatar_service import (
    AVATAR_MAX_DIMENSION,
    AVATAR_MAX_SIZE_BYTES,
    AVATAR_MAX_UPLOAD_BYTES,
    process_avatar_upload,
)


def _build_image_bytes(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    image = Image.new("RGB", (width, height), color)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_process_avatar_upload_resizes_and_compresses() -> None:
    data = _build_image_bytes(900, 700, (10, 20, 30))

    result = process_avatar_upload(data)

    assert result.content
    assert result.width <= AVATAR_MAX_DIMENSION
    assert result.height <= AVATAR_MAX_DIMENSION
    assert result.size_bytes <= AVATAR_MAX_SIZE_BYTES


def test_process_avatar_upload_rejects_invalid_bytes() -> None:
    with pytest.raises(ValueError, match="Unsupported avatar image format"):
        process_avatar_upload(b"not-an-image")


def test_process_avatar_upload_rejects_large_upload() -> None:
    oversized = b"0" * (AVATAR_MAX_UPLOAD_BYTES + 1)

    with pytest.raises(ValueError, match="Avatar upload exceeds maximum size"):
        process_avatar_upload(oversized)
