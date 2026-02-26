"""Tests for video upload validation utilities."""

from __future__ import annotations

import pytest

from local_pulse.shared import video_validator
from local_pulse.shared.video_validator import (
    VideoValidationError,
    validate_video_extension,
    validate_video_upload,
)


class DummyUploadFile:
    def __init__(self, filename: str, content: bytes, content_type: str | None = None) -> None:
        self.filename = filename
        self.content_type = content_type
        self._content = content

    async def read(self) -> bytes:
        return self._content


class FailingUploadFile:
    def __init__(self, filename: str, content_type: str | None = None) -> None:
        self.filename = filename
        self.content_type = content_type

    async def read(self) -> bytes:
        raise RuntimeError("read failed")


def _pad_to_min_size(payload: bytes) -> bytes:
    min_size = video_validator.MIN_VIDEO_SIZE_BYTES
    if len(payload) >= min_size:
        return payload
    return payload + b"\x00" * (min_size - len(payload))


def build_mp4_bytes() -> bytes:
    header = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00"
    return _pad_to_min_size(header)


def build_webm_bytes() -> bytes:
    header = b"\x1A\x45\xDF\xA3"
    return _pad_to_min_size(header)


def test_validate_video_extension_accepts_additional_types() -> None:
    assert validate_video_extension("clip.mp4") == ".mp4"
    assert validate_video_extension("clip.mov") == ".mov"
    assert validate_video_extension("clip.webm") == ".webm"
    assert validate_video_extension("clip.m4v") == ".m4v"


def test_validate_video_extension_rejects_unknown() -> None:
    with pytest.raises(VideoValidationError, match="not allowed"):
        validate_video_extension("clip.avi")


@pytest.mark.asyncio
async def test_validate_video_upload_accepts_mp4() -> None:
    content = build_mp4_bytes()
    file = DummyUploadFile("clip.mp4", content, content_type="video/mp4")

    suffix, stored_content = await validate_video_upload(file)

    assert suffix == ".mp4"
    assert stored_content == content


@pytest.mark.asyncio
async def test_validate_video_upload_accepts_webm() -> None:
    content = build_webm_bytes()
    file = DummyUploadFile("clip.webm", content, content_type="video/webm")

    suffix, stored_content = await validate_video_upload(file)

    assert suffix == ".webm"
    assert stored_content == content


@pytest.mark.asyncio
async def test_validate_video_upload_accepts_mismatched_mime_type() -> None:
    content = build_mp4_bytes()
    file = DummyUploadFile("clip.mp4", content, content_type="image/jpeg")

    suffix, stored_content = await validate_video_upload(file)

    assert suffix == ".mp4"
    assert stored_content == content


@pytest.mark.asyncio
async def test_validate_video_upload_rejects_invalid_signature() -> None:
    content = _pad_to_min_size(b"not a video")
    file = DummyUploadFile("clip.webm", content, content_type="video/webm")

    with pytest.raises(VideoValidationError, match="valid video"):
        await validate_video_upload(file)


@pytest.mark.asyncio
async def test_validate_video_upload_handles_read_error() -> None:
    file = FailingUploadFile("clip.mp4", content_type="video/mp4")

    with pytest.raises(VideoValidationError, match="Failed to read"):
        await validate_video_upload(file)
