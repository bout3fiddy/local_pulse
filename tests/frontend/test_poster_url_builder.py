from __future__ import annotations

from pathlib import Path

import logging
import pytest

from apps.frontend.services import poster_urls
from apps.frontend.services.poster_urls import InvalidPosterPathError, build_poster_url


def test_build_poster_url_http_passthrough() -> None:
    url = "https://example.com/poster.jpg"
    assert build_poster_url(url) == url


def test_build_poster_url_absolute_path(monkeypatch) -> None:
    base_dir = Path("storage/posters").resolve()
    file_path = base_dir / "accepted" / "poster.jpg"
    monkeypatch.setenv("POSTER_STORAGE_DIR", str(base_dir))

    assert build_poster_url(str(file_path)) == "/api/posters/accepted/poster.jpg"


def test_build_poster_url_relative_path(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")

    assert build_poster_url("accepted/poster.jpg") == "/api/posters/accepted/poster.jpg"


def test_build_poster_url_relative_with_base_prefix(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")

    assert (
        build_poster_url("storage/posters/accepted/poster.jpg")
        == "/api/posters/accepted/poster.jpg"
    )


def test_build_poster_url_rejects_traversal(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")

    with pytest.raises(InvalidPosterPathError):
        build_poster_url("../secrets/hidden.jpg")


def test_build_poster_url_logs_missing_render_params(caplog) -> None:
    caplog.set_level(logging.WARNING)
    poster_urls._logged_render_urls.clear()

    url = "https://example.supabase.co/storage/v1/render/image/public/posters/accepted/test.jpg"
    assert build_poster_url(url) == url

    assert "missing=width,height,resize" in caplog.text
