"""Tests for city extraction utilities."""

from __future__ import annotations

from apps.frontend.services.city_service import city_to_color, extract_city_from_google_places

DEFAULT_COLOR = "#64748b"
CITY_AMSTERDAM = "Amsterdam"
CITY_ROTTERDAM = "Rotterdam"
CITY_UTRECHT = "Utrecht"
CITY_BERLIN = "Berlin"
CITY_LONDON = "London"
COUNTRY_NETHERLANDS = "Netherlands"
COUNTRY_CODE_NL = "NL"
POSTAL_CODE = "1012"
ADDRESS_WITH_IN = f"Rhoneweg 6 in {CITY_ROTTERDAM}, {COUNTRY_NETHERLANDS}"
ADDRESS_WITH_POSTAL = f"Damrak 1, {POSTAL_CODE} {CITY_AMSTERDAM}, {COUNTRY_NETHERLANDS}"
ADDRESS_COUNTRY_ONLY = f"Some Street, {COUNTRY_NETHERLANDS}"
ADDRESS_WITH_COUNTRY_CODE = f"Some Street, {CITY_LONDON} {COUNTRY_CODE_NL}"


def test_extract_city_from_address_components_new_api() -> None:
    payload = {
        "addressComponents": [
            {"types": ["route"], "longText": "Rhoneweg"},
            {"types": ["locality"], "longText": CITY_AMSTERDAM},
        ]
    }

    assert extract_city_from_google_places(payload) == CITY_AMSTERDAM


def test_extract_city_from_address_components_legacy() -> None:
    payload = {
        "address_components": [
            {"types": ["locality"], "long_name": CITY_UTRECHT},
        ]
    }

    assert extract_city_from_google_places(payload) == CITY_UTRECHT


def test_extract_city_from_formatted_address_in_format() -> None:
    payload = {
        "formattedAddress": ADDRESS_WITH_IN,
    }

    assert extract_city_from_google_places(payload) == CITY_ROTTERDAM


def test_extract_city_falls_back_to_direct_fields() -> None:
    payload = {
        "city": CITY_BERLIN,
    }

    assert extract_city_from_google_places(payload) == CITY_BERLIN


def test_extract_city_returns_none_on_invalid_input() -> None:
    assert extract_city_from_google_places({}) is None
    assert extract_city_from_google_places(None) is None


def test_extract_city_from_formatted_address_with_postal_code() -> None:
    payload = {"formattedAddress": ADDRESS_WITH_POSTAL}

    assert extract_city_from_google_places(payload) == CITY_AMSTERDAM


def test_extract_city_ignores_country_only_address() -> None:
    payload = {"formattedAddress": ADDRESS_COUNTRY_ONLY}

    assert extract_city_from_google_places(payload) is None


def test_extract_city_ignores_country_code_suffix() -> None:
    payload = {"formattedAddress": ADDRESS_WITH_COUNTRY_CODE}

    assert extract_city_from_google_places(payload) == CITY_LONDON


def test_city_to_color_defaults_for_empty_city() -> None:
    assert city_to_color("") == DEFAULT_COLOR


def test_city_to_color_is_deterministic() -> None:
    assert city_to_color(CITY_AMSTERDAM) == city_to_color(CITY_AMSTERDAM)
