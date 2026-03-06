
from pathlib import Path

from local_pulse.public_runtime.services.poster_urls import build_poster_url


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

    assert build_poster_url("../secrets/hidden.jpg") == ""


def test_build_poster_url_http_url_passthrough_r2() -> None:
    """R2 public URLs pass through unchanged."""
    url = "https://cdn.localpulse.nl/accepted/poster.jpg"
    assert build_poster_url(url) == url
