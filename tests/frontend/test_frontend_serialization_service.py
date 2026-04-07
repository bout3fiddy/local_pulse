"""Tests for frontend serialization helpers."""

from datetime import datetime, timezone

from local_pulse.public_runtime.models import Event, EventDetail, EventSummary, Poster
from local_pulse.public_runtime.services.serialization_service import (
    event_summary_to_dict,
    serialize_event_detail,
)


def _build_event_detail() -> EventDetail:
    poster = Poster(
        poster_id="poster-1",
        file_path="posters/one.jpg",
        status="compiled",
        poster_text=None,
        overall_theme=None,
        visual_style=None,
        atmosphere=None,
        atmosphere_tags=None,
        target_audience=None,
        audience_tags=None,
        website_url=None,
        website_source=None,
        user_provided_urls=None,
        ticketing_url=None,
        vision_status=None,
        vision_completed_at=None,
        enriched_at=None,
        uploaded_by="user@example.com",
    )

    event = Event(
        event_id="poster-1",
        title="Test Event",
        description=None,
        schedule=None,
        event_datetime=datetime(2025, 1, 1, tzinfo=timezone.utc),
        event_datetimes=None,
        location="Amsterdam",
        performers=None,
        pricing=None,
        event_page_url=None,
        is_recurring=False,
        recurrence_pattern=None,
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
        is_multi_day=False,
    )

    return EventDetail(
        poster=poster,
        event=event,
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
    )


def test_event_detail_serializer_excludes_uploaded_by() -> None:
    detail = _build_event_detail()

    result = serialize_event_detail(detail)

    assert "uploaded_by" not in result["poster"]
    assert result["poster_media"] == []


def test_event_detail_serializer_surfaces_event_type() -> None:
    detail = _build_event_detail()
    detail.event.event_type = "storytelling"

    result = serialize_event_detail(detail)

    assert result["event"]["event_type"] == "storytelling"


def test_event_summary_serializer_uses_shared_datetime_helpers() -> None:
    summary = EventSummary(
        poster_id="poster-1",
        title="Test Event",
        poster_url="https://cdn.test/poster.jpg",
        event_datetime=datetime(2025, 1, 1, 20, 0, tzinfo=timezone.utc),
        event_datetimes=[],
        poster_media=[],
    )

    result = event_summary_to_dict(summary)

    assert result["event_datetime"] == "2025-01-01T20:00:00+00:00"
    assert result["event_datetimes"] is None
