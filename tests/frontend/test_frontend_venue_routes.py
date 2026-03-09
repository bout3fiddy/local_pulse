"""Tests for venue autocomplete routes."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from local_pulse.public_runtime.api.venue_routes import venue_autocomplete
from local_pulse.shared.venue_constants import (
    VENUE_AUTOCOMPLETE_MAX_RESULTS,
    VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH,
)


@pytest.mark.asyncio
async def test_venue_autocomplete_short_query_returns_empty() -> None:
    short_query = "a" * (VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH - 1)

    with patch(
        "local_pulse.public_runtime.api.venue_routes.fetch_venue_suggestions",
        new=AsyncMock(return_value=[{"label": "X", "address": "Y"}]),
    ) as mock_fetch:
        response = await venue_autocomplete(query=short_query, user_email="user@example.com")

    payload = json.loads(response.body)
    assert payload["suggestions"] == []
    mock_fetch.assert_not_awaited()


@pytest.mark.asyncio
async def test_venue_autocomplete_returns_suggestions() -> None:
    suggestions = [
        {
            "name": "Venue",
            "address": "Street 1",
            "label": "Venue - Street 1",
            "place_id": None,
            "google_maps_uri": None,
            "provider": "google_places",
        }
    ]

    with patch(
        "local_pulse.public_runtime.api.venue_routes.fetch_venue_suggestions",
        new=AsyncMock(return_value=suggestions),
    ) as mock_fetch:
        response = await venue_autocomplete(query="Venue", user_email="user@example.com")

    payload = json.loads(response.body)
    assert payload["suggestions"] == suggestions
    mock_fetch.assert_awaited_once_with(query="Venue", max_results=VENUE_AUTOCOMPLETE_MAX_RESULTS)
