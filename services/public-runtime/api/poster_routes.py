"""Poster image routes."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from local_pulse.public_runtime.api.route_constants import STATIC_CACHE_CONTROL
from local_pulse.public_runtime.config import get_poster_storage_dir
from local_pulse.shared.path_utils import normalize_storage_key

router = APIRouter()

POSTER_STORAGE_DIR = Path(get_poster_storage_dir()).resolve()


@router.get("/api/posters/{poster_path:path}")
async def get_poster_image(poster_path: str) -> FileResponse:
    """
    Serve poster images from local storage.

    Validates path to prevent traversal and only serves from POSTER_STORAGE_DIR.
    """
    try:
        safe_key = normalize_storage_key(poster_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid poster path") from None

    file_path = (POSTER_STORAGE_DIR / safe_key).resolve()
    # Use is_relative_to() for proper path containment check.
    # startswith() is vulnerable to prefix collision (e.g., /posters vs /posters2)
    if not file_path.is_relative_to(POSTER_STORAGE_DIR):
        raise HTTPException(status_code=400, detail="Invalid poster path")

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Poster not found")

    return FileResponse(
        file_path,
        headers={"Cache-Control": STATIC_CACHE_CONTROL},
    )
