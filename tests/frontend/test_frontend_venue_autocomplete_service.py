"""Tests for venue autocomplete service."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from local_pulse.public_runtime.services.venue_autocomplete_service import (
    build_venue_suggestions,
    fetch_venue_suggestions,
)
from local_pulse.shared.maps_url_builder import build_google_maps_url


def test_build_venue_suggestions_builds_label_and_dedupes() -> None:
    places = [
        {"name": "Venue One", "address": "Main Street 1"},
        {"name": "venue one", "address": "Main Street 1"},
        {"displayName": {"text": "Second Place"}, "formattedAddress": "Side Rd 2"},
    ]

    suggestions = build_venue_suggestions(places, provider="google_places")

    assert len(suggestions) == 2
    assert suggestions[0]["label"] == "Venue One - Main Street 1"
    assert suggestions[0]["provider"] == "google_places"
    assert suggestions[0]["google_maps_uri"] == build_google_maps_url(
        "Venue One", "Main Street 1", None
    )
    assert suggestions[1]["label"] == "Second Place - Side Rd 2"


@pytest.mark.asyncio
async def test_fetch_venue_suggestions_returns_normalized_results() -> None:
    extractor = MagicMock()
    extractor.autocomplete = AsyncMock(
        return_value=[{"displayName": {"text": "Venue"}, "formattedAddress": "Street 9"}]
    )

    with patch(
        "local_pulse.public_runtime.services.venue_autocomplete_service.get_google_places_api_key",
        return_value="key",
    ), patch(
        "local_pulse.public_runtime.services.venue_autocomplete_service.GooglePlacesAutocompleteExtractor",
        return_value=extractor,
    ):
        suggestions = await fetch_venue_suggestions(query="Venue", max_results=3)

    extractor.autocomplete.assert_awaited_once_with(query="Venue", max_results=3)
    assert suggestions == [
        {
            "name": "Venue",
            "address": "Street 9",
            "label": "Venue - Street 9",
            "place_id": None,
            "google_maps_uri": build_google_maps_url("Venue", "Street 9", None),
            "provider": "google_places",
        }
    ]


@pytest.mark.asyncio
async def test_fetch_venue_suggestions_raises_on_search_error() -> None:
    extractor = MagicMock()
    extractor.autocomplete = AsyncMock(side_effect=RuntimeError("boom"))

    with patch(
        "local_pulse.public_runtime.services.venue_autocomplete_service.get_google_places_api_key",
        return_value="key",
    ), patch(
        "local_pulse.public_runtime.services.venue_autocomplete_service.GooglePlacesAutocompleteExtractor",
        return_value=extractor,
    ):
        with pytest.raises(RuntimeError, match="boom"):
            await fetch_venue_suggestions(query="Venue", max_results=3)


@pytest.mark.asyncio
async def test_fetch_venue_suggestions_raises_on_missing_api_key() -> None:
    with patch(
        "local_pulse.public_runtime.services.venue_autocomplete_service.get_google_places_api_key",
        return_value=None,
    ):
        with pytest.raises(RuntimeError, match="API key missing"):
            await fetch_venue_suggestions(query="Venue", max_results=3)
