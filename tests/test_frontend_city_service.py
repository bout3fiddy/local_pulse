"""Tests for city extraction utilities."""

from apps.frontend.services.city_service import extract_city_from_google_places


def test_extract_city_from_address_components_new_api() -> None:
    payload = {
        "addressComponents": [
            {"types": ["route"], "longText": "Rhoneweg"},
            {"types": ["locality"], "longText": "Amsterdam"},
        ]
    }

    assert extract_city_from_google_places(payload) == "Amsterdam"


def test_extract_city_from_address_components_legacy() -> None:
    payload = {
        "address_components": [
            {"types": ["locality"], "long_name": "Utrecht"},
        ]
    }

    assert extract_city_from_google_places(payload) == "Utrecht"


def test_extract_city_from_formatted_address_in_format() -> None:
    payload = {
        "formattedAddress": "Rhoneweg 6 in Rotterdam, Netherlands",
    }

    assert extract_city_from_google_places(payload) == "Rotterdam"


def test_extract_city_falls_back_to_direct_fields() -> None:
    payload = {
        "city": "Berlin",
    }

    assert extract_city_from_google_places(payload) == "Berlin"


def test_extract_city_returns_none_on_invalid_input() -> None:
    assert extract_city_from_google_places({}) is None
    assert extract_city_from_google_places(None) is None
