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
from pathlib import Path

from fastapi import UploadFile

from apps.shared.image_validator import sanitize_filename
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}
ALLOWED_VIDEO_MIME_TYPES = {"video/mp4", "video/quicktime", "video/webm", "video/x-m4v"}
MIN_VIDEO_SIZE_BYTES = 1024


class VideoValidationError(Exception):
    """Raised when video validation fails."""

    pass


def validate_video_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if not ext:
        raise VideoValidationError("Video file must have an extension")
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise VideoValidationError(
            f"Video type '{ext}' not allowed. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}"
        )
    return ext


def _verify_video_signature(content: bytes) -> None:
    header = content[:64]
    if b"ftyp" in header:
        return
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return
    raise VideoValidationError("File is not a valid video")


def _validate_video_size(content: bytes) -> None:
    size_bytes = len(content)
    if size_bytes < MIN_VIDEO_SIZE_BYTES:
        raise VideoValidationError("Video file is too small")
    if size_bytes > settings.max_video_upload_bytes:
        max_mb = settings.max_video_upload_bytes / 1024 / 1024
        raise VideoValidationError(f"Video is too large. Maximum size is {max_mb:.0f}MB.")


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
    safe_name = sanitize_filename(file.filename)
    ext = validate_video_extension(safe_name)
    _validate_mime_type(file.content_type)

    try:
        content = await file.read()
    except Exception as exc:
        raise VideoValidationError(f"Failed to read uploaded video: {exc}") from exc

    _validate_video_size(content)
    _verify_video_signature(content)

    logger.info("Video upload validated: %s (%d bytes)", safe_name, len(content))
    return ext, content
