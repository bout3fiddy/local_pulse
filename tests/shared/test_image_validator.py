"""Tests for image upload validation utilities."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from local_pulse.shared import image_validator
from local_pulse.shared.image_validator import (
    ImageValidationError,
    sanitize_filename,
    validate_extension,
    validate_image_upload,
    verify_image_content,
)


class DummyUploadFile:
    def __init__(self, filename: str, content: bytes) -> None:
        self.filename = filename
        self._content = content

    async def read(self) -> bytes:
        return self._content


class FailingUploadFile:
    def __init__(self, filename: str) -> None:
        self.filename = filename

    async def read(self) -> bytes:
        raise RuntimeError("read failed")


def build_png_bytes(size: int = 64) -> bytes:
    image = Image.new("RGB", (size, size), color=(10, 20, 30))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_sanitize_filename_strips_paths() -> None:
    assert sanitize_filename("../uploads/photo.png") == "photo.png"


def test_sanitize_filename_rejects_missing() -> None:
    with pytest.raises(ImageValidationError, match="Missing filename"):
        sanitize_filename("")


def test_validate_extension_lowercases() -> None:
    assert validate_extension("PHOTO.JpG") == ".jpg"


def test_validate_extension_rejects_unknown() -> None:
    with pytest.raises(ImageValidationError, match="not allowed"):
        validate_extension("file.txt")


def test_verify_image_content_rejects_small() -> None:
    content = b"x" * (image_validator.MIN_IMAGE_SIZE - 1)

    with pytest.raises(ImageValidationError, match="too small"):
        verify_image_content(content)


def test_verify_image_content_rejects_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_validator, "MIN_IMAGE_SIZE", 1)
    monkeypatch.setattr(image_validator, "MAX_IMAGE_SIZE", 10)

    with pytest.raises(ImageValidationError, match="too large"):
        verify_image_content(b"x" * 11)


def test_verify_image_content_rejects_non_image() -> None:
    content = b"x" * (image_validator.MIN_IMAGE_SIZE + 1)

    with pytest.raises(ImageValidationError, match="valid image"):
        verify_image_content(content)


def test_verify_image_content_accepts_valid_image() -> None:
    content = build_png_bytes()

    verify_image_content(content)


@pytest.mark.asyncio
async def test_validate_image_upload_happy_path() -> None:
    content = build_png_bytes()
    file = DummyUploadFile("Photo.PNG", content)

    suffix, stored_content = await validate_image_upload(file)

    assert suffix == ".png"
    assert stored_content == content


@pytest.mark.asyncio
async def test_validate_image_upload_handles_read_error() -> None:
    file = FailingUploadFile("photo.png")

    with pytest.raises(ImageValidationError, match="Failed to read"):
        await validate_image_upload(file)
