"""Event search and detail handlers for MCP."""

from typing import Any

from local_pulse.backend.read_service import (
    get_event_detail_payload,
    get_event_summary_payload,
    search_event_cards,
)
from local_pulse.mcp.protocol.errors import MCPError, invalid_params
from local_pulse.mcp.settings import get_mcp_settings
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import EventDetailArgs, EventSummaryArgs, SearchEventsArgs


async def search_events_handler(args: SearchEventsArgs, _context: ToolContext) -> dict[str, Any]:
    """Search events with compact payloads and cursor pagination."""
    mcp_settings = get_mcp_settings()
    try:
        return await search_event_cards(
            query=args.query,
            limit=min(args.limit, mcp_settings.max_search_limit),
            cursor=args.cursor,
            max_search_window=mcp_settings.max_search_window,
            time_intent=args.time_intent,
            city=args.city,
            timezone=args.timezone,
        )
    except ValueError as exc:
        raise invalid_params(str(exc)) from exc


async def events_get_summary_handler(
    args: EventSummaryArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Fetch compact summary for one event."""
    payload = await get_event_summary_payload(args.poster_id)
    if payload is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)
    return payload


async def events_get_detail_handler(args: EventDetailArgs, _context: ToolContext) -> dict[str, Any]:
    """Fetch sectioned event detail with bounded text payloads."""
    mcp_settings = get_mcp_settings()
    try:
        payload = await get_event_detail_payload(
            poster_id=args.poster_id,
            sections=args.sections,
            max_detail_sections=mcp_settings.max_detail_sections,
            max_detail_text_chars=mcp_settings.max_detail_text_chars,
        )
    except ValueError as exc:
        raise invalid_params(str(exc)) from exc

    if payload is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)
    return payload
