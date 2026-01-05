"""Tests for venue lookup service."""

from unittest.mock import AsyncMock

import pytest

from apps.frontend.services.venue_service import lookup_and_update_venue
from apps.shared.constants import DEFAULT_VENUE_CONFIDENCE, VENUE_ENTITY_TYPES
from apps.shared.maps_url_builder import build_google_maps_url


@pytest.mark.asyncio
async def test_lookup_and_update_venue_builds_minimal_data() -> None:
    mock_conn = AsyncMock()

    result = await lookup_and_update_venue(
        conn=mock_conn,
        poster_id="poster-1",
        venue_name="Venue",
        venue_address="Address",
    )

    assert result is not None
    assert result["name"] == "Venue"
    assert result["address"] == "Address"
    assert result["google_maps_uri"] == build_google_maps_url("Venue", "Address", None)
    assert mock_conn.execute.await_args is not None


@pytest.mark.asyncio
async def test_lookup_and_update_venue_updates_entity() -> None:
    mock_conn = AsyncMock()

    result = await lookup_and_update_venue(
        conn=mock_conn,
        poster_id="poster-1",
        venue_name="Venue",
        venue_address="Address",
        place_id="place-123",
    )

    assert result is not None
    assert result["name"] == "Venue"
    assert result["place_id"] == "place-123"
    assert result["google_maps_uri"] == build_google_maps_url("Venue", "Address", "place-123")
    assert mock_conn.execute.await_args is not None
    args = mock_conn.execute.await_args.args
    assert DEFAULT_VENUE_CONFIDENCE in args
    assert list(VENUE_ENTITY_TYPES) in args
