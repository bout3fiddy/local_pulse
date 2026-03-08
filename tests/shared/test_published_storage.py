from pathlib import Path

import pytest

from local_pulse.shared.published_storage import (
    build_public_storage_url,
    build_published_poster_url,
    extract_storage_key_from_public_url,
    is_public_storage_url_allowed,
    iter_allowed_public_storage_base_urls,
    normalize_public_storage_base_url,
)


def test_normalize_public_storage_base_url_strips_trailing_slash() -> None:
    assert (
        normalize_public_storage_base_url("HTTPS://cdn.localpulse.nl/posters/")
        == "https://cdn.localpulse.nl/posters"
    )


def test_iter_allowed_public_storage_base_urls_deduplicates() -> None:
    assert iter_allowed_public_storage_base_urls(
        "https://cdn.localpulse.nl/posters/",
        "https://cdn.localpulse.nl/posters",
        None,
    ) == ("https://cdn.localpulse.nl/posters",)


def test_public_storage_url_matching_respects_base_path() -> None:
    assert is_public_storage_url_allowed(
        "https://cdn.localpulse.nl/posters/accepted/poster.jpg",
        ("https://cdn.localpulse.nl/posters",),
    )
    assert not is_public_storage_url_allowed(
        "https://cdn.localpulse.nl/other/poster.jpg",
        ("https://cdn.localpulse.nl/posters",),
    )


def test_extract_storage_key_from_public_url() -> None:
    assert (
        extract_storage_key_from_public_url(
            "https://cdn.localpulse.nl/posters/accepted/poster%20one.jpg",
            "https://cdn.localpulse.nl/posters",
        )
        == "accepted/poster one.jpg"
    )


def test_build_public_storage_url() -> None:
    assert (
        build_public_storage_url("https://cdn.localpulse.nl/posters/", "accepted/poster.jpg")
        == "https://cdn.localpulse.nl/posters/accepted/poster.jpg"
    )


def test_build_published_poster_url_converts_local_path(tmp_path: Path) -> None:
    base_dir = tmp_path / "storage" / "posters"
    file_path = base_dir / "accepted" / "poster.jpg"
    file_path.parent.mkdir(parents=True)
    file_path.write_bytes(b"poster")

    assert (
        build_published_poster_url(
            str(file_path),
            storage_dir=str(base_dir),
            allowed_public_base_urls=(),
        )
        == "/api/posters/accepted/poster.jpg"
    )


def test_build_published_poster_url_rejects_foreign_hosted_url() -> None:
    assert (
        build_published_poster_url(
            "https://example.com/poster.jpg",
            storage_dir="storage/posters",
            allowed_public_base_urls=("https://cdn.localpulse.nl",),
        )
        == ""
    )


def test_extract_storage_key_rejects_foreign_base() -> None:
    with pytest.raises(ValueError, match="does not match configured base URL"):
        extract_storage_key_from_public_url(
            "https://example.com/poster.jpg",
            "https://cdn.localpulse.nl/posters",
        )
