"""Tests for frontend event routes."""


import os

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

from local_pulse.public_runtime.api import event_routes, route_constants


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


@pytest.mark.asyncio
async def test_get_spa_events_sets_has_more_and_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_all_events", AsyncMock(return_value=[1, 2, 3]))
    monkeypatch.setattr(event_routes, "event_summary_to_dict", lambda obj: {"id": obj})

    response = await event_routes.get_spa_events(limit=2, offset=0, city=None, event_type=None, genre=None, venue=None)

    assert response.headers.get("Cache-Control") == route_constants.build_cache_control(
        route_constants.EVENTS_CACHE_MAX_AGE_SECONDS,
        route_constants.EVENTS_CACHE_SWR_SECONDS,
    )
    payload = response.body
    assert b'"has_more":true' in payload
    assert b'"count":2' in payload


@pytest.mark.asyncio
async def test_get_spa_events_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_all_events", AsyncMock(side_effect=RuntimeError("boom")))

    with pytest.raises(HTTPException) as exc_info:
        await event_routes.get_spa_events(limit=2, offset=0, city=None, event_type=None, genre=None, venue=None)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to load events"


@pytest.mark.asyncio
async def test_search_spa_events_limits_and_has_more(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "search_events", AsyncMock(return_value=[1, 2, 3]))
    monkeypatch.setattr(event_routes, "event_summary_to_dict", lambda obj: {"id": obj})

    request = event_routes.SearchEventsRequest(query="techno", limit=2)
    response = await event_routes.search_spa_events(request, _user=None)

    assert b'"has_more":true' in response.body
    assert b'"count":2' in response.body


@pytest.mark.asyncio
async def test_search_spa_events_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "search_events", AsyncMock(side_effect=RuntimeError("boom")))

    request = event_routes.SearchEventsRequest(query="techno", limit=2)

    with pytest.raises(HTTPException) as exc_info:
        await event_routes.search_spa_events(request, _user=None)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to search events"


def test_search_events_request_rejects_short_query_without_filters() -> None:
    with pytest.raises(ValidationError):
        event_routes.SearchEventsRequest(query="a", limit=2)


def test_search_events_request_clamps_short_query_when_filters_present() -> None:
    request = event_routes.SearchEventsRequest(query="a", city="Amsterdam", limit=2)
    assert request.query == ""


def test_search_events_request_rejects_timezone_without_time_intent() -> None:
    with pytest.raises(ValidationError):
        event_routes.SearchEventsRequest(timezone="America/New_York")
@pytest.mark.asyncio
async def test_get_spa_event_detail_returns_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_event_detail", AsyncMock(return_value=None))

    with pytest.raises(HTTPException) as exc:
        await event_routes.get_spa_event_detail("poster-1", user_email=None)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_spa_event_detail_serializes_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_event_detail", AsyncMock(return_value={"id": "p1"}))
    monkeypatch.setattr(event_routes, "serialize_event_detail", lambda detail, log_context=None: {"pid": detail["id"]})

    response = await event_routes.get_spa_event_detail("poster-1", user_email=None)

    assert response.status_code == 200
    assert b'"pid":"p1"' in response.body
    assert response.headers.get("Cache-Control") == route_constants.build_cache_control(
        route_constants.EVENTS_CACHE_MAX_AGE_SECONDS,
        route_constants.EVENTS_CACHE_SWR_SECONDS,
    )


@pytest.mark.asyncio
async def test_get_spa_event_detail_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_event_detail", AsyncMock(side_effect=RuntimeError("boom")))

    with pytest.raises(HTTPException) as exc_info:
        await event_routes.get_spa_event_detail("poster-1", user_email=None)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to load event"


@pytest.mark.asyncio
async def test_get_spa_event_detail_by_slug_returns_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_event_by_slug", AsyncMock(return_value=None))

    with pytest.raises(HTTPException) as exc:
        await event_routes.get_spa_event_detail_by_slug("event-slug", city_slug="amsterdam", user_email=None)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_spa_event_detail_by_slug_serializes_response(monkeypatch: pytest.MonkeyPatch) -> None:
    event_detail = SimpleNamespace(poster=SimpleNamespace(poster_id="p1"))
    get_event_by_slug_mock = AsyncMock(return_value=event_detail)
    monkeypatch.setattr(event_routes.db, "get_event_by_slug", get_event_by_slug_mock)
    monkeypatch.setattr(event_routes, "serialize_event_detail", lambda detail, log_context=None: {"pid": "p1"})

    response = await event_routes.get_spa_event_detail_by_slug(
        "event-slug",
        city_slug="amsterdam",
        user_email=None,
    )

    get_event_by_slug_mock.assert_awaited_once_with(
        city_slug="amsterdam",
        event_slug="event-slug",
        owner_email=None,
    )
    assert response.status_code == 200
    assert b'"pid":"p1"' in response.body
    assert response.headers.get("Cache-Control") == route_constants.build_cache_control(
        route_constants.EVENTS_CACHE_MAX_AGE_SECONDS,
        route_constants.EVENTS_CACHE_SWR_SECONDS,
    )


@pytest.mark.asyncio
async def test_get_spa_event_detail_by_slug_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_routes.db, "get_event_by_slug", AsyncMock(side_effect=RuntimeError("boom")))

    with pytest.raises(HTTPException) as exc_info:
        await event_routes.get_spa_event_detail_by_slug("event-slug", city_slug=None, user_email=None)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to load event"


@pytest.mark.asyncio
async def test_get_spa_event_detail_by_slug_disables_shared_cache_for_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event_detail = SimpleNamespace(poster=SimpleNamespace(poster_id="p1"))
    monkeypatch.setattr(
        event_routes.db,
        "get_event_by_slug",
        AsyncMock(return_value=event_detail),
    )
    monkeypatch.setattr(
        event_routes,
        "serialize_event_detail",
        lambda detail, log_context=None: {"pid": "p1"},
    )

    response = await event_routes.get_spa_event_detail_by_slug(
        "event-slug",
        city_slug="amsterdam",
        user_email="owner@example.com",
    )

    assert response.headers.get("Cache-Control") == event_routes.PRIVATE_EVENT_DETAIL_CACHE_CONTROL


@pytest.mark.asyncio
async def test_get_events_batch_skips_missing_details(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        event_routes.db,
        "get_events_batch",
        AsyncMock(return_value={"poster-1": None, "poster-2": {"id": "p2"}}),
    )
    monkeypatch.setattr(
        event_routes, "serialize_event_detail", lambda detail, log_context=None: {"id": detail["id"]}
    )

    request = event_routes.BatchEventsRequest(poster_ids=["poster-1", "poster-2"])
    response = await event_routes.get_events_batch(request)

    assert b'"poster-1"' not in response.body
    assert b'"poster-2"' in response.body


@pytest.mark.asyncio
async def test_get_events_batch_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        event_routes.db,
        "get_events_batch",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    request = event_routes.BatchEventsRequest(poster_ids=["poster-1"])

    with pytest.raises(HTTPException) as exc_info:
        await event_routes.get_events_batch(request)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to fetch events"
