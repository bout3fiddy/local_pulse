"""
Poster URL utilities.

Generates public URLs for poster images across local and hosted storage backends.
"""

from __future__ import annotations

import os
from pathlib import Path

from apps.shared.path_utils import normalize_storage_key

LOCAL_POSTER_ROUTE_PREFIX = "/api/posters"
DEFAULT_POSTER_STORAGE_DIR = "storage/posters"


def _get_storage_base_dir() -> tuple[Path, Path]:
    storage_dir = os.getenv("POSTER_STORAGE_DIR", DEFAULT_POSTER_STORAGE_DIR)
    raw_path = Path(storage_dir)
    return raw_path, raw_path.resolve()


def _strip_base_dir_prefix(relative_path: Path, base_dir_raw: Path) -> Path:
    base_parts = Path(os.path.normpath(base_dir_raw)).parts

    if relative_path.parts[: len(base_parts)] == base_parts:
        return Path(*relative_path.parts[len(base_parts) :])
    return relative_path


def build_poster_url(file_path: str | None) -> str:
    """
    Build a public URL for a poster file path.

    Returns:
      - Original URL for http(s) paths
      - /api/posters/<relative> for local storage paths
      - Empty string for invalid paths
    """
    if not file_path:
        return ""

    if file_path.startswith("https://") or file_path.startswith("http://"):
        return file_path

    base_dir_raw, base_dir = _get_storage_base_dir()
    path = Path(file_path)

    try:
        if path.is_absolute():
            resolved = path.resolve()
            relative = resolved.relative_to(base_dir)
        else:
            normalized = Path(os.path.normpath(file_path))
            relative = _strip_base_dir_prefix(normalized, base_dir_raw)

        safe_key = normalize_storage_key(relative.as_posix())
    except (ValueError, RuntimeError):
        return ""

    return f"{LOCAL_POSTER_ROUTE_PREFIX}/{safe_key}"
