"""Event search and detail handlers for MCP."""

from __future__ import annotations

from typing import Any

from apps.frontend.database import db as frontend_db
from apps.frontend.services.serialization_service import serialize_event_detail
from apps.mcp.protocol.errors import MCPError, invalid_params
from apps.mcp.services.url_builder import (
    build_event_frontend_url_from_detail,
    build_event_frontend_url_from_summary,
)
from apps.mcp.settings import get_mcp_settings
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import EventDetailArgs, EventSummaryArgs, SearchEventsArgs


def _compact_event_card(event: Any) -> dict[str, Any]:
    event_datetime = event.event_datetime.isoformat() if event.event_datetime else None
    return {
        "poster_id": event.poster_id,
        "title": event.title,
        "event_datetime": event_datetime,
        "location": event.location,
        "venue_name": event.venue_name,
        "venue_city": event.venue_city,
        "genres": event.genres,
        "frontend_url": build_event_frontend_url_from_summary(event),
    }


def _extract_venue_city(detail: dict[str, Any]) -> str | None:
    venue = detail.get("venue")
    if not isinstance(venue, dict):
        return None
    google_places = venue.get("google_places")
    if not isinstance(google_places, dict):
        return None
    city = google_places.get("city")
    return city if isinstance(city, str) and city.strip() else None


def _truncate_text(value: str | None, *, max_chars: int) -> tuple[str | None, bool]:
    if value is None:
        return None, False
    if len(value) <= max_chars:
        return value, False
    return value[:max_chars], True


async def search_events_handler(args: SearchEventsArgs, _context: ToolContext) -> dict[str, Any]:
    """Search events with compact payloads and cursor pagination."""

    mcp_settings = get_mcp_settings()
    limit = min(args.limit, mcp_settings.max_search_limit)
    cursor = args.cursor
    max_window = mcp_settings.max_search_window
    if cursor >= max_window:
        return {"results": [], "cursor": cursor, "next_cursor": None}

    fetch_limit = min(cursor + limit + 1, max_window)
    try:
        events = await frontend_db.search_events(
            query=args.query,
            limit=fetch_limit,
            time_intent=args.time_intent,
            city=args.city,
            timezone=args.timezone,
        )
    except ValueError as exc:
        raise invalid_params(str(exc)) from exc
    page = events[cursor : cursor + limit]
    has_more = len(events) > (cursor + limit)
    return {
        "results": [_compact_event_card(event) for event in page],
        "cursor": cursor,
        "next_cursor": cursor + limit if has_more else None,
    }


async def events_get_summary_handler(
    args: EventSummaryArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Fetch compact summary for one event."""

    detail = await frontend_db.get_event_detail(args.poster_id)
    if detail is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)

    detail_payload = serialize_event_detail(
        detail, include_private=False, log_context="mcp.summary"
    )
    frontend_url = build_event_frontend_url_from_detail(detail)
    return {
        "poster_id": args.poster_id,
        "title": detail.event.title,
        "event_datetime": detail.event.event_datetime.isoformat()
        if detail.event.event_datetime
        else None,
        "location": detail.event.location,
        "venue_city": _extract_venue_city(detail_payload),
        "performers": [performer.name for performer in detail.performers],
        "frontend_url": frontend_url,
    }


async def events_get_detail_handler(args: EventDetailArgs, _context: ToolContext) -> dict[str, Any]:
    """Fetch sectioned event detail with bounded text payloads."""

    mcp_settings = get_mcp_settings()
    if len(args.sections) > mcp_settings.max_detail_sections:
        raise invalid_params(f"sections exceeds limit ({mcp_settings.max_detail_sections})")

    detail = await frontend_db.get_event_detail(args.poster_id)
    if detail is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)

    serialized = serialize_event_detail(detail, include_private=False, log_context="mcp.detail")
    frontend_url = build_event_frontend_url_from_detail(detail)
    section_payload: dict[str, Any] = {}
    unique_sections = list(dict.fromkeys(args.sections))

    for section in unique_sections:
        if section == "event":
            section_payload["event"] = serialized["event"]
        elif section == "poster":
            section_payload["poster"] = {
                "poster_id": serialized["poster"]["poster_id"],
                "status": serialized["poster"]["status"],
                "poster_url": serialized["poster_url"],
            }
        elif section == "performers":
            section_payload["performers"] = serialized["performers"]
        elif section == "venue":
            section_payload["venue"] = serialized["venue"]
        elif section == "media":
            section_payload["media"] = serialized["poster_media"]
        elif section == "links":
            section_payload["links"] = {
                "frontend_url": frontend_url,
                "event_page_url": serialized["event"].get("event_page_url"),
            }
        elif section == "pulse_script":
            truncated_text, truncated = _truncate_text(
                serialized["poster"].get("compiled_pulse_script"),
                max_chars=mcp_settings.max_detail_text_chars,
            )
            section_payload["pulse_script"] = {
                "text": truncated_text,
                "truncated": truncated,
            }

    return {
        "poster_id": args.poster_id,
        "frontend_url": frontend_url,
        "sections": section_payload,
        "available_sections": [
            "event",
            "poster",
            "performers",
            "venue",
            "media",
            "pulse_script",
            "links",
        ],
    }
