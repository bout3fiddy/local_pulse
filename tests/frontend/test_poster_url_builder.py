
from pathlib import Path

from local_pulse.public_runtime.services.poster_urls import build_poster_url


def test_build_poster_url_absolute_path(monkeypatch) -> None:
    base_dir = Path("storage/posters").resolve()
    file_path = base_dir / "accepted" / "poster.jpg"
    monkeypatch.setenv("POSTER_STORAGE_DIR", str(base_dir))
    monkeypatch.setenv("R2_PUBLIC_URL", "")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    assert build_poster_url(str(file_path)) == "/api/posters/accepted/poster.jpg"


def test_build_poster_url_relative_path(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    assert build_poster_url("accepted/poster.jpg") == "/api/posters/accepted/poster.jpg"


def test_build_poster_url_relative_with_base_prefix(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    assert (
        build_poster_url("storage/posters/accepted/poster.jpg")
        == "/api/posters/accepted/poster.jpg"
    )


def test_build_poster_url_rejects_traversal(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    assert build_poster_url("../secrets/hidden.jpg") == ""


def test_build_poster_url_http_url_passthrough_r2(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "https://cdn.localpulse.nl")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    url = "https://cdn.localpulse.nl/accepted/poster.jpg"
    assert build_poster_url(url) == url


def test_build_poster_url_http_url_passthrough_cdn_alias(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "https://pub.example.r2.dev")
    monkeypatch.setenv("POSTER_CDN_PUBLIC_URL", "https://cdn.localpulse.nl")

    url = "https://cdn.localpulse.nl/accepted/poster.jpg"
    assert build_poster_url(url) == url


def test_build_poster_url_rejects_foreign_http_url(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "https://cdn.localpulse.nl")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    assert build_poster_url("https://example.com/poster.jpg") == ""


def test_build_poster_url_rejects_legacy_supabase_url(monkeypatch) -> None:
    monkeypatch.setenv("POSTER_STORAGE_DIR", "storage/posters")
    monkeypatch.setenv("R2_PUBLIC_URL", "https://cdn.localpulse.nl")
    monkeypatch.delenv("POSTER_CDN_PUBLIC_URL", raising=False)

    assert (
        build_poster_url(
            "https://dzubljgdchgqcgpovakw.supabase.co/storage/v1/object/public/posters/accepted/poster.jpg"
        )
        == ""
    )
