"""Tests for frontend event routes."""

from __future__ import annotations

import os

from unittest.mock import AsyncMock

import pytest

os.environ.setdefault("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

from apps.frontend.api import event_routes, route_constants


@pytest.mark.asyncio
async def test_get_events_batch_sets_cache_control(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(event_routes.db, "get_events_batch", AsyncMock(return_value={}))

    request = event_routes.BatchEventsRequest(poster_ids=["poster-1"])
    response = await event_routes.get_events_batch(request)

    expected = route_constants.build_cache_control(
        route_constants.EVENTS_CACHE_MAX_AGE_SECONDS,
        route_constants.EVENTS_CACHE_SWR_SECONDS,
    )
    assert response.headers.get("Cache-Control") == expected
