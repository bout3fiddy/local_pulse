"""Tests for poster image routes."""

from __future__ import annotations

from pathlib import Path
import pytest
from fastapi import HTTPException

from local_pulse.public_runtime.api.poster_routes import get_poster_image
from local_pulse.public_runtime.api.route_constants import STATIC_CACHE_CONTROL

INVALID_PATH = "../evil.jpg"
SAFE_FILENAME = "poster.jpg"
LINK_DIR = "link"


def _patch_storage_dir(monkeypatch: pytest.MonkeyPatch, base_dir: Path) -> None:
    monkeypatch.setattr(
        "local_pulse.public_runtime.api.poster_routes.POSTER_STORAGE_DIR",
        base_dir.resolve(),
    )


@pytest.mark.asyncio
async def test_get_poster_image_rejects_invalid_path() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await get_poster_image(INVALID_PATH)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_get_poster_image_blocks_symlink_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_dir = tmp_path / "posters"
    base_dir.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (base_dir / LINK_DIR).symlink_to(outside_dir)

    _patch_storage_dir(monkeypatch, base_dir)

    with pytest.raises(HTTPException) as exc_info:
        await get_poster_image(f"{LINK_DIR}/{SAFE_FILENAME}")

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_get_poster_image_returns_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_dir = tmp_path / "posters"
    base_dir.mkdir()
    _patch_storage_dir(monkeypatch, base_dir)

    with pytest.raises(HTTPException) as exc_info:
        await get_poster_image(SAFE_FILENAME)

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_get_poster_image_serves_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_dir = tmp_path / "posters"
    base_dir.mkdir()
    file_path = base_dir / SAFE_FILENAME
    file_path.write_text("data")

    _patch_storage_dir(monkeypatch, base_dir)

    response = await get_poster_image(SAFE_FILENAME)

    assert response.headers["Cache-Control"] == STATIC_CACHE_CONTROL
    assert Path(response.path) == file_path
