"""Shared upload file validation primitives."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from fastapi import UploadFile

ValidationErrorType = TypeVar("ValidationErrorType", bound=Exception)


def sanitize_upload_filename(
    filename: str | None,
    *,
    missing_filename_message: str,
    error_type: type[ValidationErrorType],
    invalid_filename_message: str = "Invalid filename",
) -> str:
    """Return a safe basename for uploads and reject traversal-like names."""
    if not filename:
        raise error_type(missing_filename_message)

    safe_name = os.path.basename(filename)
    if not safe_name or safe_name in (".", ".."):
        raise error_type(invalid_filename_message)
    return safe_name


def validate_file_extension(
    filename: str,
    *,
    allowed_extensions: set[str],
    missing_extension_message: str,
    invalid_extension_message: Callable[[str, set[str]], str],
    error_type: type[ValidationErrorType],
) -> str:
    """Validate and normalize file extension against an allowlist."""
    ext = Path(filename).suffix.lower()
    if not ext:
        raise error_type(missing_extension_message)
    if ext not in allowed_extensions:
        raise error_type(invalid_extension_message(ext, allowed_extensions))
    return ext


def validate_file_size(
    content: bytes,
    *,
    min_size_bytes: int,
    max_size_bytes: int,
    too_small_message: Callable[[int, int], str],
    too_large_message: Callable[[int, int], str],
    error_type: type[ValidationErrorType],
) -> None:
    """Validate content length against min/max bounds."""
    size_bytes = len(content)
    if size_bytes < min_size_bytes:
        raise error_type(too_small_message(size_bytes, min_size_bytes))
    if size_bytes > max_size_bytes:
        raise error_type(too_large_message(size_bytes, max_size_bytes))


async def read_upload_content(
    file: UploadFile,
    *,
    read_error_prefix: str,
    error_type: type[ValidationErrorType],
) -> bytes:
    """Read upload bytes and map transport/read failures to validation errors."""
    try:
        return await file.read()
    except Exception as exc:
        raise error_type(f"{read_error_prefix}: {exc}") from exc
