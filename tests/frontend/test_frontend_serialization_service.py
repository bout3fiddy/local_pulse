"""Tests for frontend serialization helpers."""

from datetime import datetime, timezone

from apps.frontend.models import Event, EventDetail, Poster
from apps.frontend.services.serialization_service import serialize_event_detail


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
        compiled_pulse_script="<script>alert(1)</script><p>OK</p>",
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
        performers=[],
        venue=None,
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
    )


def test_event_detail_serializer_excludes_uploaded_by() -> None:
    detail = _build_event_detail()

    result = serialize_event_detail(detail)

    assert "uploaded_by" not in result["poster"]
    assert result["poster_media"] == []


def test_event_detail_serializer_sanitizes_pulse_script() -> None:
    detail = _build_event_detail()

    result = serialize_event_detail(detail)

    compiled = result["poster"].get("compiled_pulse_script")
    assert compiled is not None
    assert "<script" not in compiled
