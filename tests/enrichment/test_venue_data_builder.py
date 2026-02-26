"""Tests for venue data normalization helpers."""

from local_pulse.pipeline.venues.venue_data_builder import (
    build_venue_data,
    build_venue_suggestion_label,
    normalize_place_to_venue_summary,
)


def test_build_venue_data_from_google_places() -> None:
    place = {
        "displayName": {"text": "Paradiso Amsterdam"},
        "formattedAddress": "Weteringschans 6-8, Amsterdam",
        "googleMapsUri": "https://maps.google.com/?cid=123",
        "internationalPhoneNumber": "+31 20 626 4521",
        "websiteUri": "https://paradiso.nl",
        "userRatingCount": 5000,
        "rating": 4.5,
    }

    result = build_venue_data(place, {"name": "Paradiso"}, provider="google_places")

    assert result["name"] == "Paradiso Amsterdam"
    assert result["address"] == "Weteringschans 6-8, Amsterdam"
    assert result["google_maps_uri"] == "https://maps.google.com/?cid=123"
    assert result["phone"] == "+31 20 626 4521"
    assert result["website"] == "https://paradiso.nl"
    assert result["user_rating_count"] == 5000
    assert result["provider"] == "google_places"


def test_build_venue_data_uses_cleaned_fallback_name() -> None:
    place = {
        "displayName": {"text": "   "},
        "name": "   ",
        "formattedAddress": "Example Street 12, Berlin",
        "provider": "  google_places  ",
    }

    result = build_venue_data(place, {"name": "  Venue Fallback  "}, provider="manual_provider")

    assert result["name"] == "Venue Fallback"
    assert result["address"] == "Example Street 12, Berlin"
    assert result["provider"] == "google_places"


def test_normalize_place_to_venue_summary_returns_compact_shape() -> None:
    place = {
        "displayName": {"text": "Paradiso Amsterdam"},
        "formattedAddress": "Weteringschans 6-8, Amsterdam",
        "id": "place-123",
    }

    result = normalize_place_to_venue_summary(place, provider="google_places")

    assert result == {
        "name": "Paradiso Amsterdam",
        "address": "Weteringschans 6-8, Amsterdam",
        "place_id": "place-123",
        "provider": "google_places",
    }


def test_build_venue_suggestion_label_prefers_name_and_address() -> None:
    assert build_venue_suggestion_label("Paradiso", "Weteringschans 6-8") == (
        "Paradiso - Weteringschans 6-8"
    )
    assert build_venue_suggestion_label("Paradiso", None) == "Paradiso"
