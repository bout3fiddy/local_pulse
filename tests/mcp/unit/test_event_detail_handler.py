"""Tests for MCP events_get_detail handler section mapping."""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

# Ensure frontend database module import can resolve required settings.
os.environ.setdefault("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")

from local_pulse.mcp.services import tool_handlers_events
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import EventDetailArgs


def _patch_event_detail_dependencies(
    *,
    serialized: dict[str, object],
    max_detail_sections: int = 10,
    max_detail_text_chars: int = 12,
) -> dict[str, object]:
    original_get_detail = tool_handlers_events.frontend_db.get_event_detail
    original_serialize = tool_handlers_events.serialize_event_detail
    original_build_frontend_url = tool_handlers_events.build_event_frontend_url_from_detail
    original_get_mcp_settings = tool_handlers_events.get_mcp_settings

    tool_handlers_events.frontend_db.get_event_detail = AsyncMock(return_value=object())
    tool_handlers_events.serialize_event_detail = lambda *_args, **_kwargs: serialized
    tool_handlers_events.build_event_frontend_url_from_detail = (
        lambda _detail: "https://localpulse.nl/events/p-12345678"
    )
    tool_handlers_events.get_mcp_settings = lambda: SimpleNamespace(
        max_detail_sections=max_detail_sections,
        max_detail_text_chars=max_detail_text_chars,
    )
    return {
        "get_detail": original_get_detail,
        "serialize": original_serialize,
        "build_frontend_url": original_build_frontend_url,
        "get_mcp_settings": original_get_mcp_settings,
    }


def _restore_event_detail_dependencies(originals: dict[str, object]) -> None:
    tool_handlers_events.frontend_db.get_event_detail = originals["get_detail"]
    tool_handlers_events.serialize_event_detail = originals["serialize"]
    tool_handlers_events.build_event_frontend_url_from_detail = originals["build_frontend_url"]
    tool_handlers_events.get_mcp_settings = originals["get_mcp_settings"]


@pytest.mark.asyncio
async def test_events_get_detail_handler_builds_expected_sections() -> None:
    serialized = {
        "event": {"event_page_url": "https://tickets.example/event"},
        "poster": {
            "poster_id": "p-12345678",
            "status": "processing",
            "compiled_pulse_script": "1234567890ABCDEFGHIJ",
        },
        "performers": [{"name": "DJ Test"}],
        "venue": {"name": "Venue"},
        "poster_media": [{"media_handle": "mh-1"}],
        "poster_url": "https://cdn.example/poster.jpg",
    }
    originals = _patch_event_detail_dependencies(serialized=serialized, max_detail_text_chars=10)
    try:
        args = EventDetailArgs(
            poster_id="p-12345678",
            sections=["poster", "links", "pulse_script", "poster"],
        )
        context = ToolContext(authorization=None, principal=None)

        result = await tool_handlers_events.events_get_detail_handler(args, context)
    finally:
        _restore_event_detail_dependencies(originals)

    assert result["poster_id"] == "p-12345678"
    assert result["sections"]["poster"] == {
        "poster_id": "p-12345678",
        "status": "processing",
        "poster_url": "https://cdn.example/poster.jpg",
    }
    assert result["sections"]["links"] == {
        "frontend_url": "https://localpulse.nl/events/p-12345678",
        "event_page_url": "https://tickets.example/event",
    }
    assert result["sections"]["pulse_script"] == {
        "text": "1234567890",
        "truncated": True,
    }


@pytest.mark.asyncio
async def test_events_get_detail_handler_tolerates_invalid_serialized_shapes() -> None:
    serialized = {
        "event": "unexpected",
        "poster": 123,
        "performers": "unexpected",
        "venue": None,
        "poster_media": "unexpected",
        "poster_url": 42,
    }
    originals = _patch_event_detail_dependencies(serialized=serialized, max_detail_sections=20)
    try:
        args = EventDetailArgs(
            poster_id="p-12345678",
            sections=["event", "poster", "performers", "venue", "media", "links", "pulse_script"],
        )
        context = ToolContext(authorization=None, principal=None)

        result = await tool_handlers_events.events_get_detail_handler(args, context)
    finally:
        _restore_event_detail_dependencies(originals)

    assert result["sections"]["event"] == {}
    assert result["sections"]["poster"] == {
        "poster_id": None,
        "status": None,
        "poster_url": None,
    }
    assert result["sections"]["performers"] == []
    assert result["sections"]["venue"] == {}
    assert result["sections"]["media"] == []
    assert result["sections"]["links"] == {
        "frontend_url": "https://localpulse.nl/events/p-12345678",
        "event_page_url": None,
    }
    assert result["sections"]["pulse_script"] == {"text": None, "truncated": False}
