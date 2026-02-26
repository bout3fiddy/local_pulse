"""Event search and detail handlers for MCP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from local_pulse.mcp.protocol.errors import MCPError, invalid_params
from local_pulse.mcp.services.url_builder import (
    build_event_frontend_url_from_detail,
    build_event_frontend_url_from_summary,
)
from local_pulse.mcp.settings import get_mcp_settings
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import EventDetailArgs, EventSummaryArgs, SearchEventsArgs
from local_pulse.public_runtime.database import db as frontend_db
from local_pulse.public_runtime.services.serialization_service import serialize_event_detail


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


def _as_mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_sequence(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


@dataclass(frozen=True)
class EventDetailSectionsView:
    """Typed accessor for serialized event detail sections."""

    event: dict[str, Any]
    poster: dict[str, Any]
    performers: list[Any]
    venue: dict[str, Any]
    media: list[Any]
    poster_url: str | None

    @classmethod
    def from_serialized(cls, serialized: dict[str, Any]) -> EventDetailSectionsView:
        poster_url = serialized.get("poster_url")
        return cls(
            event=_as_mapping(serialized.get("event")),
            poster=_as_mapping(serialized.get("poster")),
            performers=_as_sequence(serialized.get("performers")),
            venue=_as_mapping(serialized.get("venue")),
            media=_as_sequence(serialized.get("poster_media")),
            poster_url=poster_url if isinstance(poster_url, str) else None,
        )

    def poster_section(self) -> dict[str, Any]:
        return {
            "poster_id": self.poster.get("poster_id"),
            "status": self.poster.get("status"),
            "poster_url": self.poster_url,
        }

    def links_section(self, *, frontend_url: str) -> dict[str, Any]:
        event_page_url = self.event.get("event_page_url")
        return {
            "frontend_url": frontend_url,
            "event_page_url": event_page_url if isinstance(event_page_url, str) else None,
        }

    def pulse_script_section(self, *, max_chars: int) -> dict[str, Any]:
        pulse_script = self.poster.get("compiled_pulse_script")
        script_text = pulse_script if isinstance(pulse_script, str) else None
        truncated_text, truncated = _truncate_text(script_text, max_chars=max_chars)
        return {
            "text": truncated_text,
            "truncated": truncated,
        }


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
    sections_view = EventDetailSectionsView.from_serialized(serialized)
    section_payload: dict[str, Any] = {}
    unique_sections = list(dict.fromkeys(args.sections))

    for section in unique_sections:
        if section == "event":
            section_payload["event"] = sections_view.event
        elif section == "poster":
            section_payload["poster"] = sections_view.poster_section()
        elif section == "performers":
            section_payload["performers"] = sections_view.performers
        elif section == "venue":
            section_payload["venue"] = sections_view.venue
        elif section == "media":
            section_payload["media"] = sections_view.media
        elif section == "links":
            section_payload["links"] = sections_view.links_section(frontend_url=frontend_url)
        elif section == "pulse_script":
            section_payload["pulse_script"] = sections_view.pulse_script_section(
                max_chars=mcp_settings.max_detail_text_chars
            )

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
