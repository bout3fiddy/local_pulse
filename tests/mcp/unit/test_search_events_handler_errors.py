"""Tests for MCP search_events handler error mapping."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock

import pytest

# Ensure frontend database module import can resolve required settings.
os.environ.setdefault("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")

from apps.mcp.protocol.errors import MCPError
from apps.mcp.services import tool_handlers, tool_handlers_events
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import SearchEventsArgs


@pytest.mark.asyncio
async def test_search_events_handler_maps_value_error_to_invalid_params() -> None:
    args = SearchEventsArgs(query="test", time_intent="today", timezone="UTC")
    context = ToolContext(authorization=None, principal=None)
    mock_search = AsyncMock(side_effect=ValueError("Invalid timezone: Not/A_Real_Zone"))

    original = tool_handlers_events.frontend_db.search_events
    tool_handlers_events.frontend_db.search_events = mock_search
    try:
        with pytest.raises(MCPError) as exc_info:
            await tool_handlers_events.search_events_handler(args, context)
        assert exc_info.value.code == -32602
        assert "Invalid timezone" in exc_info.value.message
    finally:
        tool_handlers_events.frontend_db.search_events = original


@pytest.mark.asyncio
async def test_legacy_search_events_handler_maps_value_error_to_invalid_params() -> None:
    args = SearchEventsArgs(query="test", time_intent="today", timezone="UTC")
    context = ToolContext(authorization=None, principal=None)
    mock_search = AsyncMock(side_effect=ValueError("Invalid timezone: Not/A_Real_Zone"))

    original = tool_handlers.frontend_db.search_events
    tool_handlers.frontend_db.search_events = mock_search
    try:
        with pytest.raises(MCPError) as exc_info:
            await tool_handlers.search_events_handler(args, context)
        assert exc_info.value.code == -32602
        assert "Invalid timezone" in exc_info.value.message
    finally:
        tool_handlers.frontend_db.search_events = original
