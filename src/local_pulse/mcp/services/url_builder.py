"""Build website URLs returned by MCP tools."""

from __future__ import annotations

from urllib.parse import urlencode

from local_pulse.public_runtime.models import EventDetail, EventSummary
from local_pulse.public_runtime.services.seo_url_service import (
    build_event_path_from_detail,
    build_event_path_from_search_blob,
    to_absolute_url,
)


def build_event_frontend_url_from_summary(event: EventSummary) -> str:
    """Build user-facing event URL from an EventSummary object."""

    search_blob = {
        "title": event.title,
        "venue_city": event.venue_city,
        "venue_address": event.location,
        "venue_name": event.venue_name,
    }
    path = build_event_path_from_search_blob(
        poster_id=event.poster_id,
        search_blob=search_blob,
    )
    return to_absolute_url(path)


def build_event_frontend_url_from_detail(event_detail: EventDetail) -> str:
    """Build user-facing event URL from EventDetail."""

    return to_absolute_url(build_event_path_from_detail(event_detail))


def build_draft_editor_url(draft_id: str) -> str:
    """Build website URL that opens the upload editor to a specific draft."""

    query = urlencode({"upload": "1", "draftId": draft_id})
    return to_absolute_url(f"/?{query}")
