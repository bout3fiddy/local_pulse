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
    google_city: str | None = None,
    google_address: str | None = None,
    venue_name: str | None = None,
    location: str | None = None,
) -> SimpleNamespace:
    google_places: dict[str, str] = {}
    if google_city is not None:
        google_places["city"] = google_city
    if google_address is not None:
        google_places["address"] = google_address
    venue = (
        SimpleNamespace(google_places=google_places, name=venue_name)
        if google_places or venue_name is not None
        else None
    )
    event = SimpleNamespace(title="Example Event", location=location)
    poster = SimpleNamespace(poster_id="poster-1")
    return SimpleNamespace(venue=venue, event=event, poster=poster)


def test_get_city_slug_from_event_detail_prefers_google_places_city() -> None:
    event_detail = _build_event_detail(google_city="Utrecht", location="Venue, Netherlands")
    assert get_city_slug_from_event_detail(event_detail) == "utrecht"


def test_get_city_slug_from_event_detail_uses_google_places_address_when_city_missing() -> None:
    event_detail = _build_event_detail(
        google_address="Lijnbaansgracht, Amsterdam, Netherlands",
        location="Lijnbaansgracht, Amsterdam",
    )
    assert get_city_slug_from_event_detail(event_detail) == "amsterdam"


def test_build_event_path_from_detail_uses_google_places_address_when_city_missing() -> None:
    event_detail = _build_event_detail(
        google_address="Lijnbaansgracht, Amsterdam, Netherlands",
        location="Lijnbaansgracht, Amsterdam",
    )
    assert build_event_path_from_detail(event_detail) == "/events/amsterdam/e/example-event--poster-1/"


def test_get_city_slug_from_event_detail_uses_penultimate_location_segment_for_addresses() -> None:
    event_detail = _build_event_detail(location="TivoliVredenburg, Utrecht, Netherlands")
    assert get_city_slug_from_event_detail(event_detail) == "utrecht"


def test_get_city_slug_from_event_detail_strips_postal_prefix_from_city_segment() -> None:
    event_detail = _build_event_detail(location="Vredenburg 37A, 3511 BD Utrecht, Netherlands")
    assert get_city_slug_from_event_detail(event_detail) == "utrecht"


def test_get_city_slug_from_event_detail_uses_city_segment_when_two_parts_include_venue_name() -> None:
    event_detail = _build_event_detail(venue_name="Venue", location="Venue, Amsterdam")
    assert get_city_slug_from_event_detail(event_detail) == "amsterdam"


def test_get_city_slug_from_event_detail_uses_first_segment_for_city_country_two_part_location() -> None:
    event_detail = _build_event_detail(location="Amsterdam, Netherlands")
    assert get_city_slug_from_event_detail(event_detail) == "amsterdam"


def test_get_city_slug_from_event_detail_does_not_match_city_as_venue_substring() -> None:
    event_detail = _build_event_detail(
        venue_name="Amsterdam Arena",
        location="Amsterdam, Netherlands",
    )
    assert get_city_slug_from_event_detail(event_detail) == "amsterdam"


def test_build_event_path_from_search_blob_prefers_google_places_city() -> None:
    path = build_event_path_from_search_blob(
        poster_id="poster-1",
        search_blob={"title": "City Clash", "venue_city": "Den Haag"},
        venue_google_places={"city": "The Hague"},
    )
    assert path == "/events/the-hague/e/city-clash--poster-1/"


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
