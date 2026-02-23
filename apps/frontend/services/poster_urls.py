"""
Poster URL utilities.

Generates public URLs for poster images across local and hosted storage backends.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from apps.shared.path_utils import normalize_storage_key
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

LOCAL_POSTER_ROUTE_PREFIX = "/api/posters"
SUPABASE_RENDER_PATH_SEGMENT = "/storage/v1/render/image/public/"
RENDER_REQUIRED_PARAMS = ("width", "height", "resize")
RENDER_LOG_LIMIT = 20
_logged_render_urls: set[str] = set()


class InvalidPosterPathError(ValueError):
    """Raised when a poster storage path cannot be normalized safely."""


def _get_storage_base_dir() -> tuple[Path, Path]:
    storage_dir = settings.poster_storage_dir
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
        if SUPABASE_RENDER_PATH_SEGMENT in file_path:
            parsed = urlparse(file_path)
            params = parse_qs(parsed.query)
            missing = [param for param in RENDER_REQUIRED_PARAMS if param not in params]
            if missing and len(_logged_render_urls) < RENDER_LOG_LIMIT:
                key = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                if key not in _logged_render_urls:
                    _logged_render_urls.add(key)
                    logger.warning(
                        "Poster URL uses Supabase render without params (missing=%s): %s",
                        ",".join(missing),
                        parsed.path,
                    )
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
    except (ValueError, RuntimeError) as exc:
        logger.warning("Invalid poster path for URL generation: %s", exc)
        raise InvalidPosterPathError(str(exc)) from exc

    return f"{LOCAL_POSTER_ROUTE_PREFIX}/{safe_key}"
