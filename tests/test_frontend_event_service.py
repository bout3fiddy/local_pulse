"""Tests for event timing utilities."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.frontend.models import EventSummary
from apps.frontend.services.event_service import (
    build_active_filters,
    classify_event_timing,
    count_events_by_timing,
    filter_events_by_timing,
    matches_date_bucket,
    sort_events_by_recency,
)
from tests.constants import (
TEST_DAY_10,
TEST_DAY_5,
TEST_DAY_15,
    TEST_HOUR_14,
    TEST_MONTH_JANUARY,
    TEST_YEAR_2025,
)

REFERENCE_TIME = datetime(
    TEST_YEAR_2025,
    TEST_MONTH_JANUARY,
    TEST_DAY_10,
    TEST_HOUR_14,
    tzinfo=ZoneInfo("UTC"),
)
TEST_DAY_6 = 6
DAY_OFFSET_ONE = 1
DAY_OFFSET_TWO = 2
DAY_OFFSET_THREE = 3
DAY_OFFSET_EIGHT = 8
DAY_OFFSET_NEGATIVE_ONE = -1
DAY_OFFSET_NEGATIVE_TWO = -2
BUCKET_TODAY = "today"
BUCKET_THIS_WEEK = "this_week"
BUCKET_NEXT_WEEK = "next_week"
BUCKET_PAST = "past"
BUCKET_UNKNOWN = "whenever"
FILTER_CITY = "amsterdam"
FILTER_EVENT_TYPE = "music"
FILTER_GENRE = "techno"
FILTER_VENUE = "paradiso"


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
        "is_rejected": False,
        "rejection_reason": None,
        "rejection_details": None,
    }
    base.update(overrides)
    return EventSummary(**base)


@pytest.mark.parametrize(
    "bucket, date_offset_days, expected",
    [
        (BUCKET_TODAY, 0, True),
        (BUCKET_THIS_WEEK, DAY_OFFSET_TWO, True),
        (BUCKET_NEXT_WEEK, DAY_OFFSET_EIGHT, True),
        (BUCKET_PAST, DAY_OFFSET_NEGATIVE_ONE, True),
    ],
)
def test_matches_date_bucket(bucket: str, date_offset_days: int, expected: bool) -> None:
    reference = datetime(TEST_YEAR_2025, TEST_MONTH_JANUARY, TEST_DAY_6, tzinfo=ZoneInfo("UTC"))
    event_datetime = reference + timedelta(days=date_offset_days)

    event = _build_event(event_datetime=event_datetime)

    assert matches_date_bucket(event, bucket, reference) is expected


def test_matches_date_bucket_returns_false_for_unknown_bucket() -> None:
    event_datetime = REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE)
    event = _build_event(event_datetime=event_datetime)

    assert matches_date_bucket(event, BUCKET_UNKNOWN, REFERENCE_TIME) is False


def test_matches_date_bucket_uses_event_datetimes() -> None:
    reference = datetime(TEST_YEAR_2025, TEST_MONTH_JANUARY, TEST_DAY_6, tzinfo=ZoneInfo("UTC"))
    event_datetimes = [
        reference + timedelta(days=DAY_OFFSET_ONE),
        reference + timedelta(days=DAY_OFFSET_TWO),
    ]
    event = _build_event(event_datetimes=event_datetimes)

    assert matches_date_bucket(event, BUCKET_THIS_WEEK, reference) is True


def test_matches_date_bucket_past_requires_all_dates_past() -> None:
    reference = datetime(TEST_YEAR_2025, TEST_MONTH_JANUARY, TEST_DAY_6, tzinfo=ZoneInfo("UTC"))
    event_datetimes = [
        reference + timedelta(days=DAY_OFFSET_NEGATIVE_ONE),
        reference + timedelta(days=DAY_OFFSET_ONE),
    ]
    event = _build_event(event_datetimes=event_datetimes)

    assert matches_date_bucket(event, BUCKET_PAST, reference) is False


def test_classify_event_timing_handles_upcoming_and_past() -> None:
    upcoming_event = _build_event(
        poster_id="upcoming",
        event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
    )
    past_event = _build_event(
        poster_id="past",
        event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_NEGATIVE_ONE),
    )

    upcoming_timing = classify_event_timing(upcoming_event, REFERENCE_TIME)
    past_timing = classify_event_timing(past_event, REFERENCE_TIME)

    assert upcoming_timing.is_upcoming is True
    assert upcoming_timing.is_past is False
    assert past_timing.is_upcoming is False
    assert past_timing.is_past is True


def test_classify_event_timing_uses_next_upcoming_date() -> None:
    event = _build_event(
        event_datetimes=[
            REFERENCE_TIME + timedelta(days=DAY_OFFSET_NEGATIVE_ONE),
            REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
        ]
    )

    timing = classify_event_timing(event, REFERENCE_TIME)

    assert timing.is_upcoming is True
    assert timing.sort_key.date() == (REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE)).date()


def test_classify_event_timing_defaults_to_upcoming_without_date() -> None:
    event = _build_event(event_datetime=None)

    timing = classify_event_timing(event, REFERENCE_TIME)

    assert timing.is_upcoming is True
    assert timing.is_past is False


def test_sort_events_by_recency_orders_upcoming_then_past() -> None:
    events = [
        _build_event(
            poster_id="upcoming-late",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_THREE),
        ),
        _build_event(
            poster_id="past-old",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_NEGATIVE_TWO),
        ),
        _build_event(
            poster_id="upcoming-soon",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
        ),
        _build_event(
            poster_id="past-recent",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_NEGATIVE_ONE),
        ),
    ]

    sorted_events = sort_events_by_recency(events, REFERENCE_TIME)

    assert [event.poster_id for event in sorted_events] == [
        "upcoming-soon",
        "upcoming-late",
        "past-recent",
        "past-old",
    ]


def test_sort_events_by_recency_places_no_date_last_in_upcoming() -> None:
    events = [
        _build_event(
            poster_id="no-date",
            event_datetime=None,
        ),
        _build_event(
            poster_id="upcoming",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
        ),
    ]

    sorted_events = sort_events_by_recency(events, REFERENCE_TIME)

    assert [event.poster_id for event in sorted_events] == ["upcoming", "no-date"]


def test_build_active_filters_sets_has_active() -> None:
    active = build_active_filters(
        city=FILTER_CITY,
        event_type=FILTER_EVENT_TYPE,
        genre=FILTER_GENRE,
        venue=FILTER_VENUE,
        date_bucket=BUCKET_TODAY,
    )

    assert active.has_active is True
    assert active.filters["city"] == FILTER_CITY
    assert active.filters["date_bucket"] == BUCKET_TODAY


def test_build_active_filters_handles_empty() -> None:
    active = build_active_filters()

    assert active.has_active is False
    assert all(value is None for value in active.filters.values())


def test_filter_events_by_timing_excludes_past_when_disabled() -> None:
    events = [
        _build_event(
            poster_id="upcoming",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
        ),
        _build_event(
            poster_id="past",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_NEGATIVE_ONE),
        ),
    ]

    filtered = filter_events_by_timing(
        events, include_upcoming=True, include_past=False, reference_time=REFERENCE_TIME
    )

    assert [event.poster_id for event in filtered] == ["upcoming"]


def test_filter_events_by_timing_returns_empty_when_disabled() -> None:
    events = [
        _build_event(
            poster_id="upcoming",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
        ),
    ]

    filtered = filter_events_by_timing(
        events, include_upcoming=False, include_past=False, reference_time=REFERENCE_TIME
    )

    assert filtered == []


def test_count_events_by_timing_counts_upcoming_and_past() -> None:
    events = [
        _build_event(
            poster_id="upcoming",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_ONE),
        ),
        _build_event(
            poster_id="past",
            event_datetime=REFERENCE_TIME + timedelta(days=DAY_OFFSET_NEGATIVE_ONE),
        ),
    ]

    counts = count_events_by_timing(events, REFERENCE_TIME)

    assert counts["upcoming"] == DAY_OFFSET_ONE
    assert counts["past"] == DAY_OFFSET_ONE
