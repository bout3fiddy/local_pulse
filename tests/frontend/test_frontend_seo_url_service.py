"""Tests for SEO URL path helpers."""


import os
from types import SimpleNamespace

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.services.seo_url_service import (
    build_event_path_from_detail,
    build_event_path_from_search_blob,
    get_city_slug_from_event_detail,
    normalize_city_slug_for_lookup,
)


def _build_event_detail(
    *,
    venue_city: str | None = None,
    venue_name: str | None = None,
) -> SimpleNamespace:
    event = SimpleNamespace(title="Example Event")
    poster = SimpleNamespace(poster_id="poster-1")
    return SimpleNamespace(
        event=event,
        poster=poster,
        venue_city=venue_city,
        venue_name=venue_name,
    )


def test_get_city_slug_from_event_detail_uses_venue_city() -> None:
    event_detail = _build_event_detail(venue_city="Utrecht")
    assert get_city_slug_from_event_detail(event_detail) == "utrecht"


def test_get_city_slug_from_event_detail_returns_none_without_city() -> None:
    event_detail = _build_event_detail()
    assert get_city_slug_from_event_detail(event_detail) is None


def test_build_event_path_from_detail_uses_venue_city() -> None:
    event_detail = _build_event_detail(venue_city="Amsterdam")
    assert build_event_path_from_detail(event_detail) == "/events/amsterdam/e/example-event--poster-1/"


def test_build_event_path_from_detail_uses_venue_name_and_city() -> None:
    event_detail = _build_event_detail(
        venue_city="Amsterdam",
        venue_name="Paradiso",
    )
    assert (
        build_event_path_from_detail(event_detail)
        == "/events/amsterdam/e/example-event--poster-1/"
    )


def test_get_city_slug_from_event_detail_uses_venue_city_with_venue_name() -> None:
    event_detail = _build_event_detail(
        venue_city="Amsterdam",
        venue_name="Paradiso",
    )
    assert get_city_slug_from_event_detail(event_detail) == "amsterdam"


def test_build_event_path_from_search_blob_uses_venue_city() -> None:
    path = build_event_path_from_search_blob(
        poster_id="poster-1",
        search_blob={"title": "City Clash", "venue_city": "Den Haag"},
    )
    assert path == "/events/den-haag/e/city-clash--poster-1/"


def test_build_event_path_from_search_blob_falls_back_to_address_city_segment() -> None:
    path = build_event_path_from_search_blob(
        poster_id="poster-1",
        search_blob={
            "title": "Address Event",
            "venue_name": "TivoliVredenburg",
            "venue_address": "TivoliVredenburg, 3511 BD Utrecht, Netherlands",
        },
    )
    assert path == "/events/utrecht/e/address-event--poster-1/"


def test_build_event_path_from_search_blob_unescapes_html_entities_in_title() -> None:
    path = build_event_path_from_search_blob(
        poster_id="poster-1",
        search_blob={
            "title": "Ruben &amp; Friends",
            "venue_city": "Amsterdam",
        },
    )
    assert path == "/events/amsterdam/e/ruben-friends--poster-1/"


def test_normalize_city_slug_for_lookup_returns_none_for_empty_input() -> None:
    assert normalize_city_slug_for_lookup("   ") is None


def test_normalize_city_slug_for_lookup_slugifies_input() -> None:
    assert normalize_city_slug_for_lookup(" New York ") == "new-york"
