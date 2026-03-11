"""Tests for the dedicated CLI REST read routes."""

import os
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

from local_pulse.public_runtime.api import cli_read_routes


@pytest.mark.asyncio
async def test_get_cli_info_returns_rest_surface_metadata() -> None:
    response = await cli_read_routes.get_cli_info()

    assert response["mode"] == "read_write"
    assert response["surface"] == "rest"
    assert response["version"] == cli_read_routes.CLI_API_VERSION


@pytest.mark.asyncio
async def test_get_cli_directives_returns_cached_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        cli_read_routes,
        "cached_ingest_directives_payload",
        lambda: {"directives_version": "2026-03-11"},
    )

    response = await cli_read_routes.get_cli_directives()

    assert response.status_code == 200
    assert b'"directives_version":"2026-03-11"' in response.body
    assert response.headers.get("Cache-Control") == "no-store"


@pytest.mark.asyncio
async def test_search_cli_events_returns_compact_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    search_mock = AsyncMock(
        return_value={"results": [], "cursor": 3, "next_cursor": None}
    )
    monkeypatch.setattr(cli_read_routes, "search_event_cards", search_mock)

    response = await cli_read_routes.search_cli_events(
        query="techno",
        time_intent="today",
        city="Amsterdam",
        timezone="Europe/Amsterdam",
        limit=10,
        cursor=3,
    )

    search_mock.assert_awaited_once_with(
        query="techno",
        limit=10,
        cursor=3,
        max_search_window=cli_read_routes.CLI_SEARCH_WINDOW_MAX,
        time_intent="today",
        city="Amsterdam",
        timezone="Europe/Amsterdam",
    )
    assert response.status_code == 200
    assert b'"cursor":3' in response.body
    assert response.headers.get("Cache-Control") == "no-store"


@pytest.mark.asyncio
async def test_get_cli_event_summary_returns_404(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        cli_read_routes,
        "get_event_summary_payload",
        AsyncMock(return_value=None),
    )

    with pytest.raises(HTTPException) as exc_info:
        await cli_read_routes.get_cli_event_summary("missing")

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Event not found"


@pytest.mark.asyncio
async def test_get_cli_event_detail_passes_sections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    detail_mock = AsyncMock(
        return_value={
            "poster_id": "poster-1",
            "frontend_url": "https://localpulse.nl/events/e/poster-1/",
            "sections": {"event": {}},
            "available_sections": ["event"],
        }
    )
    monkeypatch.setattr(cli_read_routes, "get_event_detail_payload", detail_mock)

    response = await cli_read_routes.get_cli_event_detail(
        "poster-1",
        sections="event,links",
    )

    detail_mock.assert_awaited_once_with(
        poster_id="poster-1",
        sections=["event", "links"],
        max_detail_sections=cli_read_routes.CLI_DETAIL_SECTIONS_MAX,
        max_detail_text_chars=cli_read_routes.CLI_DETAIL_TEXT_MAX_CHARS,
    )
    assert response.status_code == 200
    assert b'"poster_id":"poster-1"' in response.body


@pytest.mark.asyncio
async def test_get_cli_event_detail_maps_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        cli_read_routes,
        "get_event_detail_payload",
        AsyncMock(side_effect=ValueError("sections exceeds limit (7)")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await cli_read_routes.get_cli_event_detail("poster-1", sections="event")

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "sections exceeds limit (7)"
