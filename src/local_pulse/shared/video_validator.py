"""
Video Validator - Secure Video Upload Validation Module

Provides basic validation for video uploads:
- Filename sanitization
- Extension allowlist
- MIME type allowlist
- File size limits
- Basic video signature check
"""

from __future__ import annotations

import logging

from fastapi import UploadFile

from local_pulse.shared.file_validator import (
    read_upload_content,
    sanitize_upload_filename,
    validate_file_extension,
    validate_file_size,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}
ALLOWED_VIDEO_MIME_TYPES = {"video/mp4", "video/quicktime", "video/webm", "video/x-m4v"}
MIN_VIDEO_SIZE_BYTES = 1024


class VideoValidationError(Exception):
    """Raised when video validation fails."""

    pass


def _sanitize_video_filename(filename: str | None) -> str:
    return sanitize_upload_filename(
        filename,
        missing_filename_message=(
            "Missing filename in upload. Please ensure the file has a valid filename."
        ),
        error_type=VideoValidationError,
    )


def validate_video_extension(filename: str) -> str:
    return validate_file_extension(
        filename,
        allowed_extensions=ALLOWED_VIDEO_EXTENSIONS,
        missing_extension_message="Video file must have an extension",
        invalid_extension_message=(
            lambda ext, allowed: (
                f"Video type '{ext}' not allowed. Allowed: {', '.join(sorted(allowed))}"
            )
        ),
        error_type=VideoValidationError,
    )


def _verify_video_signature(content: bytes) -> None:
    header = content[:64]
    if b"ftyp" in header:
        return
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return
    raise VideoValidationError("File is not a valid video")


def _validate_video_size(content: bytes) -> None:
    validate_file_size(
        content,
        min_size_bytes=MIN_VIDEO_SIZE_BYTES,
        max_size_bytes=settings.max_video_upload_bytes,
        too_small_message=lambda _size, _minimum: "Video file is too small",
        too_large_message=(
            lambda _size, maximum: (
                f"Video is too large. Maximum size is {maximum / 1024 / 1024:.0f}MB."
            )
        ),
        error_type=VideoValidationError,
    )


def _validate_mime_type(content_type: str | None) -> None:
    if not content_type:
        return
    normalized = content_type.split(";", 1)[0].strip().lower()
    if not normalized.startswith("video/"):
        return
    if normalized not in ALLOWED_VIDEO_MIME_TYPES:
        raise VideoValidationError(
            f"Invalid video content type '{content_type}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_MIME_TYPES))}"
        )


async def validate_video_upload(file: UploadFile) -> tuple[str, bytes]:
    """
    Validate video upload and return (extension, content).
    """
    safe_name = _sanitize_video_filename(file.filename)
    ext = validate_video_extension(safe_name)
    _validate_mime_type(file.content_type)

    content = await read_upload_content(
        file,
        read_error_prefix="Failed to read uploaded video",
        error_type=VideoValidationError,
    )

    _validate_video_size(content)
    _verify_video_signature(content)

    logger.info("Video upload validated: %s (%d bytes)", safe_name, len(content))
    return ext, content
