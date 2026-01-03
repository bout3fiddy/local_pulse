"""Tests for event timing utilities."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.frontend.models import EventSummary
from apps.frontend.services.event_service import matches_date_bucket


def _build_event(**overrides) -> EventSummary:
    base = {
        "poster_id": "poster-1",
        "title": "Event",
        "poster_url": "/poster.jpg",
        "schedule": None,
        "event_datetime": None,
        "event_datetimes": None,
        "location": None,
        "venue_name": None,
        "venue_city": None,
        "performers": None,
        "overall_theme": None,
        "atmosphere": None,
        "atmosphere_tags": None,
        "event_type": None,
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "is_series_instance": False,
        "series_name": None,
        "is_rejected": False,
        "rejection_reason": None,
        "rejection_details": None,
    }
    base.update(overrides)
    return EventSummary(**base)


@pytest.mark.parametrize(
    "bucket, date_offset_days, expected",
    [
        ("today", 0, True),
        ("this_week", 2, True),
        ("next_week", 8, True),
        ("past", -1, True),
    ],
)
def test_matches_date_bucket(bucket: str, date_offset_days: int, expected: bool) -> None:
    reference = datetime(2025, 1, 8, tzinfo=ZoneInfo("UTC"))
    event_datetime = reference + timedelta(days=date_offset_days)

    event = _build_event(event_datetime=event_datetime)

    assert matches_date_bucket(event, bucket, reference) is expected


def test_recurring_matches_bucket_today() -> None:
    reference = datetime(2025, 1, 7, tzinfo=ZoneInfo("UTC"))  # Tuesday

    event = _build_event(
        is_recurring=True,
        recurrence_pattern="every tuesday",
    )

    assert matches_date_bucket(event, "today", reference) is True
