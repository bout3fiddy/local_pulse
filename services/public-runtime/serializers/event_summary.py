"""Event summary serializers for frontend responses."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any

from local_pulse.public_runtime.models import EventSummary, PosterMedia
from local_pulse.public_runtime.utils.search_blob import SearchBlobFields


def build_event_summary(
    *,
    poster_id: str,
    poster_url: str,
    poster_media: list[PosterMedia],
    fields: SearchBlobFields,
    event_datetime: datetime | None,
    event_datetimes: list[datetime] | None,
    location: str | None,
    genres: list[str] | None,
    pricing: dict[str, Any] | None,
    overall_theme: str | None,
    atmosphere: str | None,
    is_rejected: bool,
    rejection_reason: str | None,
    rejection_details: str | None,
) -> EventSummary:
    """Build an EventSummary object from extracted search_blob fields."""
    raw_title = fields["title"] or "Event"
    title = html.unescape(str(raw_title))
    return EventSummary(
        poster_id=poster_id,
        title=title,
        schedule=None,
        event_datetime=event_datetime,
        event_datetimes=event_datetimes,
        location=location,
        venue_name=fields["venue_name"],
        venue_city=fields["venue_city"],
        venue_maps_url=fields["venue_maps_url"],
        performers=fields["performers"],
        genres=genres,
        pricing=pricing,
        overall_theme=overall_theme,
        atmosphere=atmosphere,
        atmosphere_tags=fields["atmosphere_tags"] or None,
        event_type=fields["event_type"],
        poster_url=poster_url,
        poster_media=poster_media,
        is_recurring=fields["is_recurring"],
        recurrence_pattern=fields["recurrence_pattern"],
        is_multi_day=fields["is_multi_day"],
        is_series_instance=False,
        series_name=None,
        is_rejected=is_rejected,
        rejection_reason=rejection_reason,
        rejection_details=rejection_details,
    )


__all__ = ["build_event_summary"]
