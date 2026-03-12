"""Shared read payload builders for CLI REST routes and read-only MCP."""

from dataclasses import dataclass
from typing import Any, Self

from local_pulse.backend.database import db
from local_pulse.backend.event_serialization import serialize_event_detail
from local_pulse.backend.url_service import (
    build_event_path_from_detail,
    build_event_path_from_search_blob,
    to_absolute_url,
)

AVAILABLE_DETAIL_SECTIONS = [
    "event",
    "poster",
    "performers",
    "venue",
    "media",
    "pulse_script",
    "links",
]


def compact_event_card(event: Any) -> dict[str, Any]:
    """Build the compact search card returned by public read surfaces."""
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


def build_event_frontend_url_from_summary(event: Any) -> str:
    """Build user-facing event URL from a summary object."""
    search_blob = {
        "title": event.title,
        "venue_city": event.venue_city,
        "venue_address": event.location,
        "venue_name": event.venue_name,
    }
    return to_absolute_url(
        build_event_path_from_search_blob(
            poster_id=event.poster_id,
            search_blob=search_blob,
        )
    )


def build_event_frontend_url_from_detail(event_detail: Any) -> str:
    """Build user-facing event URL from event detail."""
    return to_absolute_url(build_event_path_from_detail(event_detail))


def extract_venue_city(detail: dict[str, Any]) -> str | None:
    """Read venue city from serialized event detail."""
    venue = detail.get("venue")
    if not isinstance(venue, dict):
        return None
    google_places = venue.get("google_places")
    if not isinstance(google_places, dict):
        return None
    city = google_places.get("city")
    return city if isinstance(city, str) and city.strip() else None


def truncate_text(value: str | None, *, max_chars: int) -> tuple[str | None, bool]:
    """Truncate a text field to a bounded size."""
    if value is None:
        return None, False
    if len(value) <= max_chars:
        return value, False
    return value[:max_chars], True


def as_mapping(value: Any) -> dict[str, Any]:
    """Return object values as mappings and coerce invalid shapes to empty objects."""
    return value if isinstance(value, dict) else {}


def as_sequence(value: Any) -> list[Any]:
    """Return list values and coerce invalid shapes to empty lists."""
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
    def from_serialized(cls, serialized: dict[str, Any]) -> Self:
        poster_url = serialized.get("poster_url")
        return cls(
            event=as_mapping(serialized.get("event")),
            poster=as_mapping(serialized.get("poster")),
            performers=as_sequence(serialized.get("performers")),
            venue=as_mapping(serialized.get("venue")),
            media=as_sequence(serialized.get("poster_media")),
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
        truncated_text, truncated = truncate_text(script_text, max_chars=max_chars)
        return {
            "text": truncated_text,
            "truncated": truncated,
        }


async def search_event_cards(
    *,
    query: str,
    limit: int,
    cursor: int,
    max_search_window: int,
    time_intent: str | None = None,
    city: str | None = None,
    timezone: str | None = None,
) -> dict[str, Any]:
    """Search events with compact payloads and cursor pagination."""
    if cursor >= max_search_window:
        return {"results": [], "cursor": cursor, "next_cursor": None}

    fetch_limit = min(cursor + limit + 1, max_search_window)
    events = await db.search_events(
        query=query,
        limit=fetch_limit,
        time_intent=time_intent,
        city=city,
        timezone=timezone,
    )
    page = events[cursor : cursor + limit]
    has_more = len(events) > (cursor + limit)
    return {
        "results": [compact_event_card(event) for event in page],
        "cursor": cursor,
        "next_cursor": cursor + limit if has_more else None,
    }


async def get_event_summary_payload(poster_id: str) -> dict[str, Any] | None:
    """Fetch compact summary for one event."""
    detail = await db.get_event_detail(poster_id)
    if detail is None:
        return None

    detail_payload = serialize_event_detail(
        detail, include_private=False, log_context="public.summary"
    )
    return {
        "poster_id": poster_id,
        "title": detail.event.title,
        "event_datetime": detail.event.event_datetime.isoformat()
        if detail.event.event_datetime
        else None,
        "location": detail.event.location,
        "venue_city": extract_venue_city(detail_payload),
        "performers": [performer.name for performer in detail.performers],
        "frontend_url": build_event_frontend_url_from_detail(detail),
    }


async def get_event_detail_payload(
    *,
    poster_id: str,
    sections: list[str],
    max_detail_sections: int,
    max_detail_text_chars: int,
) -> dict[str, Any] | None:
    """Fetch sectioned event detail with bounded text payloads."""
    if len(sections) > max_detail_sections:
        raise ValueError(f"sections exceeds limit ({max_detail_sections})")

    detail = await db.get_event_detail(poster_id)
    if detail is None:
        return None

    serialized = serialize_event_detail(detail, include_private=False, log_context="public.detail")
    frontend_url = build_event_frontend_url_from_detail(detail)
    sections_view = EventDetailSectionsView.from_serialized(serialized)
    section_payload: dict[str, Any] = {}

    for section in dict.fromkeys(sections):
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
                max_chars=max_detail_text_chars
            )

    return {
        "poster_id": poster_id,
        "frontend_url": frontend_url,
        "sections": section_payload,
        "available_sections": AVAILABLE_DETAIL_SECTIONS,
    }
