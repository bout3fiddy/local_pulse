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
        tags=None,
        user_provided_urls=None,
        ticketing_url=None,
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


def test_event_detail_poster_payload_has_tags_not_atmosphere_tags() -> None:
    """Poster payload uses 'tags' key, not 'atmosphere_tags' or 'overall_theme'."""
    detail = _build_event_detail()
    detail.poster.tags = ["electronic", "dance"]

    result = serialize_event_detail(detail)

    assert result["poster"]["tags"] == ["electronic", "dance"]
    assert "atmosphere_tags" not in result["poster"]
    assert "overall_theme" not in result["poster"]


def test_event_detail_event_payload_has_tags_not_genre_vibe_type() -> None:
    """Event payload uses 'tags' key, not 'genre_tags'/'vibe_tags'/'type_tags'/'location'."""
    detail = _build_event_detail()
    detail.event.tags = ["techno", "underground"]

    result = serialize_event_detail(detail)

    assert result["event"]["tags"] == ["techno", "underground"]
    assert "genre_tags" not in result["event"]
    assert "vibe_tags" not in result["event"]
    assert "type_tags" not in result["event"]
    assert "location" not in result["event"]


def test_event_summary_to_dict_has_tags_not_old_fields() -> None:
    """EventSummary dict uses 'tags', not 'location'/'genres'/'overall_theme'/'atmosphere'/'atmosphere_tags'."""
    summary = EventSummary(
        poster_id="poster-1",
        title="Test Event",
        poster_url="https://cdn.test/poster.jpg",
        event_datetime=None,
        event_datetimes=None,
        poster_media=[],
        tags=["ambient", "chill"],
    )

    result = event_summary_to_dict(summary)

    assert result["tags"] == ["ambient", "chill"]
    assert "location" not in result
    assert "genres" not in result
    assert "overall_theme" not in result
    assert "atmosphere" not in result
    assert "atmosphere_tags" not in result


def test_event_detail_serializer_includes_event_datetime_ranges() -> None:
    """event_datetime_ranges round-trips through the detail serializer."""
    detail = _build_event_detail()
    detail.event.event_datetime_ranges = [
        {"start": "2026-05-23T23:00:00+00:00", "stop": "2026-05-24T06:00:00+00:00"},
        {"start": "2026-05-24T23:00:00+00:00", "stop": None},
    ]

    result = serialize_event_detail(detail)

    assert result["event"]["event_datetime_ranges"] == [
        {"start": "2026-05-23T23:00:00+00:00", "stop": "2026-05-24T06:00:00+00:00"},
        {"start": "2026-05-24T23:00:00+00:00", "stop": None},
    ]


def test_event_detail_serializer_event_datetime_ranges_defaults_to_none() -> None:
    """Legacy events without ranges serialize with event_datetime_ranges=None."""
    detail = _build_event_detail()

    result = serialize_event_detail(detail)

    assert result["event"]["event_datetime_ranges"] is None
