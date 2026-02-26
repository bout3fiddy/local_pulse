"""Tests for Google Maps URL builder."""

from urllib.parse import quote_plus

from local_pulse.shared.maps_url_builder import build_google_maps_url
from local_pulse.shared.settings import settings


def test_build_google_maps_url_with_place_id_and_address() -> None:
    base = settings.google_maps_search_base_url.rstrip("/")
    url = build_google_maps_url("Venue Name", "Main Street 1", "place123")

    expected_query = quote_plus("Venue Name, Main Street 1")
    expected_place = quote_plus("place123")
    assert url == f"{base}/?api=1&query={expected_query}&query_place_id={expected_place}"


def test_build_google_maps_url_without_place_id() -> None:
    base = settings.google_maps_search_base_url.rstrip("/")
    url = build_google_maps_url("Venue Name", "Main Street 1", None)

    expected_query = quote_plus("Venue Name, Main Street 1")
    assert url == f"{base}/?api=1&query={expected_query}"


def test_build_google_maps_url_with_place_id_only() -> None:
    base = settings.google_maps_search_base_url.rstrip("/")
    url = build_google_maps_url(None, None, "place123")

    expected_query = quote_plus("place123")
    expected_place = quote_plus("place123")
    assert url == f"{base}/?api=1&query={expected_query}&query_place_id={expected_place}"
