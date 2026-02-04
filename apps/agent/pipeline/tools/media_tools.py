from __future__ import annotations

import hashlib
import io
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

from apps.ingestion.core.video_processor import (
    extract_poster_frame,
    probe_video_metadata,
    transcode_video,
)
from apps.shared.image_validator import (
    ImageValidationError,
    sanitize_filename,
    validate_extension,
    verify_image_content,
)
from apps.shared.video_validator import (
    VideoValidationError,
    _validate_mime_type,
    _validate_video_size,
    _verify_video_signature,
    validate_video_extension,
)


def _infer_media_type(filename: str, content_type: str | None) -> str:
    if content_type and content_type.lower().startswith("video/"):
        return "video"
    ext = Path(filename).suffix.lower()
    if ext in {".mp4", ".mov", ".webm", ".m4v"}:
        return "video"
    return "image"


def _read_file_bytes(file_path: str) -> bytes:
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")
    return path.read_bytes()


def _validate_image_bytes(filename: str, content: bytes) -> str:
    safe_name = sanitize_filename(filename)
    ext = validate_extension(safe_name)
    verify_image_content(content)
    return ext


def _validate_video_bytes(
    filename: str,
    content: bytes,
    content_type: str | None,
) -> str:
    safe_name = sanitize_filename(filename)
    ext = validate_video_extension(safe_name)
    _validate_mime_type(content_type)
    _validate_video_size(content)
    _verify_video_signature(content)
    return ext


def _image_dimensions(content: bytes) -> tuple[int | None, int | None]:
    try:
        with Image.open(io.BytesIO(content)) as image:
            return image.size[0], image.size[1]
    except Exception:
        return None, None


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


async def prepare_media_from_path(
    *,
    file_path: str,
    filename: str | None = None,
    content_type: str | None = None,
    media_type: str | None = None,
    transcode: bool = False,
    extract_poster: bool = False,
) -> dict[str, Any]:
    name = filename or Path(file_path).name
    inferred_type = media_type or _infer_media_type(name, content_type)
    content = _read_file_bytes(file_path)

    if inferred_type == "video":
        ext = _validate_video_bytes(name, content, content_type)
        metadata = await probe_video_metadata(file_path)
        output_dir = tempfile.mkdtemp(prefix="agentic-media-")
        transcoded_path = None
        poster_frame_path = None
        if transcode:
            transcoded_path = await transcode_video(file_path, output_dir)
        if extract_poster:
            source_path = transcoded_path or file_path
            poster_frame_path = await extract_poster_frame(source_path, output_dir)
        return {
            "media_type": "video",
            "extension": ext,
            "content_type": content_type,
            "sha256": _sha256_bytes(content),
            "metadata": metadata or {},
            "transcoded_path": transcoded_path,
            "poster_frame_path": poster_frame_path,
        }

    try:
        ext = _validate_image_bytes(name, content)
    except ImageValidationError as exc:
        raise ImageValidationError(str(exc)) from exc

    width, height = _image_dimensions(content)
    return {
        "media_type": "image",
        "extension": ext,
        "content_type": content_type,
        "sha256": _sha256_bytes(content),
        "metadata": {
            "width": width,
            "height": height,
        },
        "transcoded_path": None,
        "poster_frame_path": None,
    }


__all__ = ["prepare_media_from_path", "VideoValidationError", "ImageValidationError"]
