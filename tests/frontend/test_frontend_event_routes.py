"""Tests for frontend event routes."""

from __future__ import annotations

import os

from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

os.environ.setdefault("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

from local_pulse.public_runtime.api import event_routes, route_constants
from local_pulse.public_runtime.api.event_routes import (
    ProductTelemetryRequest,
    TelemetryEventName,
    extract_ip_region,
)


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


def test_product_telemetry_requires_anon_for_non_baseline() -> None:
    with pytest.raises(ValidationError):
        ProductTelemetryRequest(event_name=TelemetryEventName.EVENT_LIKED, route="/")


def test_product_telemetry_requires_query_fields_for_search_with_anon() -> None:
    with pytest.raises(ValidationError):
        ProductTelemetryRequest(
            event_name=TelemetryEventName.SEARCH_SUBMITTED,
            route="/",
            anon_id=uuid4(),
            query=None,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [("results_count", None), ("status", None)],
)
def test_product_telemetry_requires_results_and_status(field: str, value: object) -> None:
    payload: dict[str, object] = {
        "event_name": TelemetryEventName.SEARCH_SUBMITTED,
        "route": "/",
        "anon_id": uuid4(),
        "query": "dance",
        "results_count": 1,
        "status": "success",
    }
    payload[field] = value

    with pytest.raises(ValidationError):
        ProductTelemetryRequest(**payload)


def test_extract_ip_region_checks_lowercase() -> None:
    headers = {"cf-ipcountry": "NL"}
    assert extract_ip_region(headers) == "NL"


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
async def test_record_product_telemetry_sanitizes_when_anonymous(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: dict[str, dict] = {}

    async def _capture(payload: dict[str, object]) -> None:
        recorded["payload"] = payload

    monkeypatch.setattr(event_routes.db, "record_product_telemetry", _capture)

    request = ProductTelemetryRequest(
        event_name=TelemetryEventName.EVENT_VIEWED,
        route="/home",
        anon_id=None,
    )
    http_request = SimpleNamespace(headers={"CF-IPCountry": "US"})

    response = await event_routes.record_product_telemetry(request, http_request, _user=None)

    assert response.status_code == 204
    payload = recorded["payload"]
    assert payload["query"] == ""
    assert payload["results_count"] == 0
    assert payload["ip_region"] is None
    assert payload["event_properties"] is None


@pytest.mark.asyncio
async def test_record_product_telemetry_preserves_unknown_results_for_anonymous_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, dict] = {}

    async def _capture(payload: dict[str, object]) -> None:
        recorded["payload"] = payload

    monkeypatch.setattr(event_routes.db, "record_product_telemetry", _capture)

    request = ProductTelemetryRequest(
        event_name=TelemetryEventName.SEARCH_SUBMITTED,
        route="/search",
        anon_id=None,
    )
    http_request = SimpleNamespace(headers={})

    response = await event_routes.record_product_telemetry(request, http_request, _user=None)

    assert response.status_code == 204
    payload = recorded["payload"]
    assert payload["results_count"] is None
    assert payload["query"] == ""


@pytest.mark.asyncio
async def test_record_product_telemetry_overrides_non_search_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, dict] = {}

    async def _capture(payload: dict[str, object]) -> None:
        recorded["payload"] = payload

    monkeypatch.setattr(event_routes.db, "record_product_telemetry", _capture)

    request = ProductTelemetryRequest(
        event_name=TelemetryEventName.EVENT_VIEWED,
        route="/home",
        anon_id=uuid4(),
        query="house",
        results_count=5,
        status="error",
        error_message="oops",
    )
    http_request = SimpleNamespace(headers={"CF-IPCountry": "CA"})

    response = await event_routes.record_product_telemetry(request, http_request, _user=None)

    assert response.status_code == 204
    payload = recorded["payload"]
    assert payload["query"] == ""
    assert payload["results_count"] == 0
    assert payload["status"] == "success"
    assert payload["error_message"] is None
    assert payload["ip_region"] == "CA"


@pytest.mark.asyncio
async def test_record_product_telemetry_swallows_errors(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("ERROR")
    monkeypatch.setattr(
        event_routes.db,
        "record_product_telemetry",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    request = ProductTelemetryRequest(
        event_name=TelemetryEventName.EVENT_VIEWED,
        route="/home",
        anon_id=uuid4(),
    )
    http_request = SimpleNamespace(headers={})

    response = await event_routes.record_product_telemetry(request, http_request, _user=None)

    assert response.status_code == 204
    assert "Failed to record product telemetry" in caplog.text


@pytest.mark.asyncio
async def test_delete_product_telemetry_calls_db(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {}

    async def _delete(anon_id: str) -> None:
        called["anon_id"] = anon_id

    monkeypatch.setattr(event_routes.db, "delete_telemetry_by_anon_id", _delete)

    anon = uuid4()
    request = event_routes.DeleteTelemetryRequest(anon_id=anon)
    response = await event_routes.delete_product_telemetry(request)

    assert response.status_code == 204
    assert called["anon_id"] == str(anon)


@pytest.mark.asyncio
async def test_delete_product_telemetry_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        event_routes.db,
        "delete_telemetry_by_anon_id",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    request = event_routes.DeleteTelemetryRequest(anon_id=uuid4())

    with pytest.raises(HTTPException) as exc_info:
        await event_routes.delete_product_telemetry(request)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to delete telemetry"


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
        await event_routes.get_spa_event_detail_by_slug("event-slug", city_slug="amsterdam", _user_email=None)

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
        _user_email=None,
    )

    get_event_by_slug_mock.assert_awaited_once_with(city_slug="amsterdam", event_slug="event-slug")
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
        await event_routes.get_spa_event_detail_by_slug("event-slug", city_slug=None, _user_email=None)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to load event"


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
