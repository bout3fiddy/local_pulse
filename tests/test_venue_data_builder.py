"""Tests for venue data normalization helpers."""

from apps.enrichment.services.venue_data_builder import build_venue_data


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
