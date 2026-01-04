"""Tests for venue lookup service."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.frontend.services.venue_service import lookup_and_update_venue
from apps.shared.constants import DEFAULT_VENUE_CONFIDENCE, VENUE_ENTITY_TYPES


@pytest.mark.asyncio
async def test_lookup_and_update_venue_skips_without_api_key() -> None:
    with (
        patch("apps.frontend.services.venue_service.get_venue_provider", return_value="google_places"),
        patch("apps.frontend.services.venue_service.get_google_places_api_key", return_value=None),
    ):
        result = await lookup_and_update_venue(
            conn=MagicMock(),
            poster_id="poster-1",
            venue_name="Venue",
            venue_address="Address",
        )

    assert result is None


@pytest.mark.asyncio
async def test_lookup_and_update_venue_updates_entity() -> None:
    mock_conn = AsyncMock()
    fake_place = {
        "displayName": {"text": "Venue Name"},
        "formattedAddress": "Venue Address",
        "rating": 4.5,
        "websiteUri": "https://venue.example",
        "internationalPhoneNumber": "+1 555 555",
        "googleMapsUri": "https://maps.example",
        "id": "place-123",
        "addressComponents": [],
    }

    extractor = MagicMock()
    extractor.provider = MagicMock()
    extractor.provider.value = "google_places"
    extractor.search_places = AsyncMock(return_value=[fake_place])

    with (
        patch("apps.frontend.services.venue_service.get_venue_provider", return_value="google_places"),
        patch("apps.frontend.services.venue_service.get_google_places_api_key", return_value="key"),
        patch("apps.frontend.services.venue_service.create_places_extractor", return_value=extractor),
    ):
        result = await lookup_and_update_venue(
            conn=mock_conn,
            poster_id="poster-1",
            venue_name="Venue",
            venue_address="Address",
        )

    assert result is not None
    assert result["name"] == "Venue Name"
    assert mock_conn.execute.await_args is not None
    args = mock_conn.execute.await_args.args
    assert DEFAULT_VENUE_CONFIDENCE in args
    assert list(VENUE_ENTITY_TYPES) in args
