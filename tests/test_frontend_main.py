"""Tests for frontend main endpoints."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from apps.frontend.main import get_spa_events
from apps.frontend.models import EventSummary


def _make_event_summary(poster_id: str) -> EventSummary:
    return EventSummary(poster_id=poster_id, title=f"Event {poster_id}", poster_url="/api/posters/x.jpg")


@pytest.mark.asyncio
async def test_get_spa_events_paginates_with_offset() -> None:
    events = [_make_event_summary("1"), _make_event_summary("2"), _make_event_summary("3")]

    with patch(
        "apps.frontend.main.db.get_all_events",
        new=AsyncMock(return_value=events),
    ) as mock_get_all:
        response = await get_spa_events(limit=2, offset=5)

    payload = json.loads(response.body)

    assert payload["count"] == 2
    assert payload["has_more"] is True
    assert len(payload["events"]) == 2
    assert mock_get_all.await_args is not None
    assert mock_get_all.await_args.kwargs["limit"] == 3
    assert mock_get_all.await_args.kwargs["offset"] == 5


@pytest.mark.asyncio
async def test_get_spa_events_returns_has_more_false_when_under_limit() -> None:
    events = [_make_event_summary("1"), _make_event_summary("2")]

    with patch(
        "apps.frontend.main.db.get_all_events",
        new=AsyncMock(return_value=events),
    ):
        response = await get_spa_events(limit=3, offset=0)

    payload = json.loads(response.body)

    assert payload["count"] == 2
    assert payload["has_more"] is False
    assert len(payload["events"]) == 2
