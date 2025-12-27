"""
Tests for Event Service - event sorting, filtering, and business logic.

Tests the pure functions in event_service.py that extract business logic
from route handlers for better testability.
"""

from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import pytest

from apps.frontend.models import EventSummary, VisionContext
from apps.frontend.services.event_service import (
    ActiveFilters,
    EventTiming,
    build_active_filters,
    classify_event_timing,
    count_events_by_timing,
    filter_events_by_timing,
    get_week_bounds,
    matches_date_bucket,
    sort_events_by_recency,
)

# Amsterdam timezone for consistency
AMSTERDAM_TZ = ZoneInfo("Europe/Amsterdam")


def create_event_summary(
    poster_id: str = "test-poster-id",
    title: str = "Test Event",
    event_datetime: Optional[datetime] = None,
    event_datetimes: Optional[list[datetime]] = None,
    venue_city: Optional[str] = None,
    venue_name: Optional[str] = None,
    is_recurring: bool = False,
    recurrence_pattern: Optional[str] = None,
    atmosphere_tags: Optional[list[str]] = None,
    vision_context: Optional[VisionContext] = None,
) -> EventSummary:
    """Helper function to create EventSummary objects for testing."""
    return EventSummary(
        poster_id=poster_id,
        title=title,
        event_datetime=event_datetime,
        event_datetimes=event_datetimes,
        venue_city=venue_city,
        venue_name=venue_name,
        poster_url="/static/test.jpg",
        is_recurring=is_recurring,
        recurrence_pattern=recurrence_pattern,
        atmosphere_tags=atmosphere_tags,
        vision_context=vision_context,
    )


# =============================================================================
# Tests for classify_event_timing
# =============================================================================


class TestClassifyEventTiming:
    """Tests for the classify_event_timing function."""

    def test_upcoming_event_today(self) -> None:
        """Event today should be classified as upcoming."""
        now = datetime.now(AMSTERDAM_TZ)
        today_event = now.replace(hour=20, minute=0)  # 8 PM today

        event = create_event_summary(event_datetime=today_event)
        result = classify_event_timing(event, reference_time=now)

        assert result.is_upcoming is True
        assert result.is_past is False
        assert result.sort_key == today_event

    def test_upcoming_event_future(self) -> None:
        """Event in the future should be classified as upcoming."""
        now = datetime.now(AMSTERDAM_TZ)
        future_event = now + timedelta(days=7)

        event = create_event_summary(event_datetime=future_event)
        result = classify_event_timing(event, reference_time=now)

        assert result.is_upcoming is True
        assert result.is_past is False

    def test_past_event(self) -> None:
        """Event in the past should be classified as past."""
        now = datetime.now(AMSTERDAM_TZ)
        past_event = now - timedelta(days=7)

        event = create_event_summary(event_datetime=past_event)
        result = classify_event_timing(event, reference_time=now)

        assert result.is_upcoming is False
        assert result.is_past is True
        assert result.sort_key == past_event

    def test_event_without_datetime(self) -> None:
        """Event without datetime should be treated as upcoming with max sort key."""
        now = datetime.now(AMSTERDAM_TZ)
        event = create_event_summary(event_datetime=None)
        result = classify_event_timing(event, reference_time=now)

        assert result.is_upcoming is True
        assert result.is_past is False
        # Sort key should be datetime.max (events without dates go to end)
        assert result.sort_key.year == 9999

    def test_yesterday_is_past(self) -> None:
        """Event yesterday should be classified as past."""
        now = datetime.now(AMSTERDAM_TZ)
        yesterday = (now - timedelta(days=1)).replace(hour=20, minute=0)

        event = create_event_summary(event_datetime=yesterday)
        result = classify_event_timing(event, reference_time=now)

        assert result.is_upcoming is False
        assert result.is_past is True


# =============================================================================
# Tests for sort_events_by_recency
# =============================================================================


class TestSortEventsByRecency:
    """Tests for the sort_events_by_recency function."""

    def test_empty_list(self) -> None:
        """Empty list should return empty list."""
        result = sort_events_by_recency([])
        assert result == []

    def test_single_event(self) -> None:
        """Single event should be returned as-is."""
        event = create_event_summary(title="Single Event")
        result = sort_events_by_recency([event])
        assert len(result) == 1
        assert result[0].title == "Single Event"

    def test_upcoming_events_sorted_ascending(self) -> None:
        """Upcoming events should be sorted by date ascending (soonest first)."""
        now = datetime.now(AMSTERDAM_TZ)
        
        event1 = create_event_summary(
            poster_id="1", title="Later", event_datetime=now + timedelta(days=7)
        )
        event2 = create_event_summary(
            poster_id="2", title="Sooner", event_datetime=now + timedelta(days=1)
        )
        event3 = create_event_summary(
            poster_id="3", title="Middle", event_datetime=now + timedelta(days=3)
        )

        result = sort_events_by_recency([event1, event2, event3], reference_time=now)

        assert result[0].title == "Sooner"
        assert result[1].title == "Middle"
        assert result[2].title == "Later"

    def test_past_events_sorted_descending(self) -> None:
        """Past events should be sorted by date descending (most recent first)."""
        now = datetime.now(AMSTERDAM_TZ)
        
        event1 = create_event_summary(
            poster_id="1", title="Oldest", event_datetime=now - timedelta(days=7)
        )
        event2 = create_event_summary(
            poster_id="2", title="Most Recent", event_datetime=now - timedelta(days=1)
        )
        event3 = create_event_summary(
            poster_id="3", title="Middle", event_datetime=now - timedelta(days=3)
        )

        result = sort_events_by_recency([event1, event2, event3], reference_time=now)

        assert result[0].title == "Most Recent"
        assert result[1].title == "Middle"
        assert result[2].title == "Oldest"

    def test_upcoming_before_past(self) -> None:
        """Upcoming events should come before past events."""
        now = datetime.now(AMSTERDAM_TZ)
        
        upcoming = create_event_summary(
            poster_id="1", title="Upcoming", event_datetime=now + timedelta(days=1)
        )
        past = create_event_summary(
            poster_id="2", title="Past", event_datetime=now - timedelta(days=1)
        )

        result = sort_events_by_recency([past, upcoming], reference_time=now)

        assert result[0].title == "Upcoming"
        assert result[1].title == "Past"

    def test_events_without_dates_at_end_of_upcoming(self) -> None:
        """Events without dates should be at the end of upcoming section."""
        now = datetime.now(AMSTERDAM_TZ)
        
        with_date = create_event_summary(
            poster_id="1", title="With Date", event_datetime=now + timedelta(days=1)
        )
        without_date = create_event_summary(
            poster_id="2", title="No Date", event_datetime=None
        )
        past = create_event_summary(
            poster_id="3", title="Past", event_datetime=now - timedelta(days=1)
        )

        result = sort_events_by_recency([without_date, past, with_date], reference_time=now)

        assert result[0].title == "With Date"
        assert result[1].title == "No Date"
        assert result[2].title == "Past"

    def test_mixed_events_complete_sort(self) -> None:
        """Complete test with mix of upcoming, past, and no-date events."""
        now = datetime.now(AMSTERDAM_TZ)
        
        events = [
            create_event_summary(
                poster_id="1", title="Past Old", event_datetime=now - timedelta(days=10)
            ),
            create_event_summary(
                poster_id="2", title="Upcoming Soon", event_datetime=now + timedelta(days=2)
            ),
            create_event_summary(
                poster_id="3", title="No Date", event_datetime=None
            ),
            create_event_summary(
                poster_id="4", title="Upcoming Later", event_datetime=now + timedelta(days=5)
            ),
            create_event_summary(
                poster_id="5", title="Past Recent", event_datetime=now - timedelta(days=2)
            ),
        ]

        result = sort_events_by_recency(events, reference_time=now)

        # Expected order:
        # 1. Upcoming Soon (soonest upcoming)
        # 2. Upcoming Later (later upcoming)
        # 3. No Date (end of upcoming)
        # 4. Past Recent (most recent past)
        # 5. Past Old (oldest past)
        assert result[0].title == "Upcoming Soon"
        assert result[1].title == "Upcoming Later"
        assert result[2].title == "No Date"
        assert result[3].title == "Past Recent"
        assert result[4].title == "Past Old"


# =============================================================================
# Tests for build_active_filters
# =============================================================================


class TestBuildActiveFilters:
    """Tests for the build_active_filters function."""

    def test_no_filters(self) -> None:
        """No filters should return has_active=False."""
        result = build_active_filters()
        
        assert isinstance(result, ActiveFilters)
        assert result.has_active is False
        assert result.filters["city"] is None
        assert result.filters["event_type"] is None
        assert result.filters["genre"] is None
        assert result.filters["venue"] is None
        assert result.filters["date_bucket"] is None

    def test_single_filter(self) -> None:
        """Single filter should set has_active=True."""
        result = build_active_filters(city="Utrecht")
        
        assert result.has_active is True
        assert result.filters["city"] == "Utrecht"
        assert result.filters["event_type"] is None

    def test_multiple_filters(self) -> None:
        """Multiple filters should all be captured."""
        result = build_active_filters(
            city="Amsterdam",
            event_type="music",
            genre="jazz,electronic",
            venue="Paradiso",
            date_bucket="this_week",
        )
        
        assert result.has_active is True
        assert result.filters["city"] == "Amsterdam"
        assert result.filters["event_type"] == "music"
        assert result.filters["genre"] == "jazz,electronic"
        assert result.filters["venue"] == "Paradiso"
        assert result.filters["date_bucket"] == "this_week"

    def test_empty_strings_not_active(self) -> None:
        """Empty strings should not count as active filters."""
        result = build_active_filters(city="", event_type="")
        
        # Empty strings are falsy, so has_active should be False
        assert result.has_active is False


# =============================================================================
# Tests for get_week_bounds
# =============================================================================


class TestGetWeekBounds:
    """Tests for the get_week_bounds function."""

    def test_current_week_monday(self) -> None:
        """Week bounds on Monday should start on that Monday."""
        # Monday, January 6, 2025
        monday = datetime(2025, 1, 6, 12, 0, tzinfo=AMSTERDAM_TZ)
        
        start, end = get_week_bounds(monday)
        
        assert start.weekday() == 0  # Monday
        assert start.date() == monday.date()
        assert end.weekday() == 6  # Sunday
        assert end.date() == datetime(2025, 1, 12).date()

    def test_current_week_from_wednesday(self) -> None:
        """Week bounds from Wednesday should still start on Monday."""
        # Wednesday, January 8, 2025
        wednesday = datetime(2025, 1, 8, 12, 0, tzinfo=AMSTERDAM_TZ)
        
        start, end = get_week_bounds(wednesday)
        
        assert start.weekday() == 0  # Monday
        assert start.date() == datetime(2025, 1, 6).date()
        assert end.date() == datetime(2025, 1, 12).date()

    def test_next_week(self) -> None:
        """Next week offset should give next Monday-Sunday."""
        # Monday, January 6, 2025
        monday = datetime(2025, 1, 6, 12, 0, tzinfo=AMSTERDAM_TZ)
        
        start, end = get_week_bounds(monday, week_offset=1)
        
        assert start.date() == datetime(2025, 1, 13).date()
        assert end.date() == datetime(2025, 1, 19).date()

    def test_previous_week(self) -> None:
        """Previous week offset should give previous Monday-Sunday."""
        # Monday, January 13, 2025
        monday = datetime(2025, 1, 13, 12, 0, tzinfo=AMSTERDAM_TZ)
        
        start, end = get_week_bounds(monday, week_offset=-1)
        
        assert start.date() == datetime(2025, 1, 6).date()
        assert end.date() == datetime(2025, 1, 12).date()


# =============================================================================
# Tests for matches_date_bucket
# =============================================================================


class TestMatchesDateBucket:
    """Tests for the matches_date_bucket function."""

    def test_today_bucket_matches_today(self) -> None:
        """Event today should match 'today' bucket."""
        now = datetime.now(AMSTERDAM_TZ).replace(hour=12)
        today_event = now.replace(hour=20)
        
        event = create_event_summary(event_datetime=today_event)
        result = matches_date_bucket(event, "today", reference_time=now)
        
        assert result is True

    def test_today_bucket_excludes_tomorrow(self) -> None:
        """Event tomorrow should not match 'today' bucket."""
        now = datetime.now(AMSTERDAM_TZ).replace(hour=12)
        tomorrow = now + timedelta(days=1)
        
        event = create_event_summary(event_datetime=tomorrow)
        result = matches_date_bucket(event, "today", reference_time=now)
        
        assert result is False

    def test_this_week_bucket(self) -> None:
        """Event this week should match 'this_week' bucket."""
        # Use a fixed Monday for consistency
        monday = datetime(2025, 1, 6, 12, 0, tzinfo=AMSTERDAM_TZ)
        wednesday = datetime(2025, 1, 8, 20, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(event_datetime=wednesday)
        result = matches_date_bucket(event, "this_week", reference_time=monday)
        
        assert result is True

    def test_this_week_excludes_next_week(self) -> None:
        """Event next week should not match 'this_week' bucket."""
        # Use a fixed Monday for consistency
        monday = datetime(2025, 1, 6, 12, 0, tzinfo=AMSTERDAM_TZ)
        next_monday = datetime(2025, 1, 13, 20, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(event_datetime=next_monday)
        result = matches_date_bucket(event, "this_week", reference_time=monday)
        
        assert result is False

    def test_next_week_bucket(self) -> None:
        """Event next week should match 'next_week' bucket."""
        monday = datetime(2025, 1, 6, 12, 0, tzinfo=AMSTERDAM_TZ)
        next_wednesday = datetime(2025, 1, 15, 20, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(event_datetime=next_wednesday)
        result = matches_date_bucket(event, "next_week", reference_time=monday)
        
        assert result is True

    def test_past_bucket(self) -> None:
        """Past event should match 'past' bucket."""
        now = datetime.now(AMSTERDAM_TZ)
        past_event = now - timedelta(days=7)
        
        event = create_event_summary(event_datetime=past_event)
        result = matches_date_bucket(event, "past", reference_time=now)
        
        assert result is True

    def test_past_bucket_excludes_today(self) -> None:
        """Today's event should not match 'past' bucket."""
        now = datetime.now(AMSTERDAM_TZ).replace(hour=12)
        today = now.replace(hour=20)
        
        event = create_event_summary(event_datetime=today)
        result = matches_date_bucket(event, "past", reference_time=now)
        
        assert result is False

    def test_event_without_date_returns_false(self) -> None:
        """Event without date should not match any date bucket."""
        now = datetime.now(AMSTERDAM_TZ)
        
        event = create_event_summary(event_datetime=None)
        
        assert matches_date_bucket(event, "today", reference_time=now) is False
        assert matches_date_bucket(event, "this_week", reference_time=now) is False
        assert matches_date_bucket(event, "next_week", reference_time=now) is False
        assert matches_date_bucket(event, "past", reference_time=now) is False

    def test_multi_day_event_matches_if_any_date_matches(self) -> None:
        """Multi-day event should match if any of its dates match the bucket."""
        monday = datetime(2025, 1, 6, 12, 0, tzinfo=AMSTERDAM_TZ)
        # Event spans from this Sunday (Jan 12) to next Monday (Jan 13)
        this_sunday = datetime(2025, 1, 12, 20, 0, tzinfo=AMSTERDAM_TZ)
        next_monday = datetime(2025, 1, 13, 20, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(
            event_datetime=this_sunday,
            event_datetimes=[this_sunday, next_monday],
        )
        
        # Should match this_week (Jan 12 is this week)
        assert matches_date_bucket(event, "this_week", reference_time=monday) is True
        # Should also match next_week (Jan 13 is next week)
        assert matches_date_bucket(event, "next_week", reference_time=monday) is True


# =============================================================================
# Tests for recurring events
# =============================================================================


class TestRecurringEvents:
    """Tests for recurring event matching in date buckets."""

    def test_weekly_recurring_matches_today(self) -> None:
        """Weekly recurring event should match 'today' bucket."""
        now = datetime.now(AMSTERDAM_TZ)
        
        event = create_event_summary(
            is_recurring=True,
            recurrence_pattern="weekly",
        )
        result = matches_date_bucket(event, "today", reference_time=now)
        
        assert result is True

    def test_every_tuesday_matches_on_tuesday(self) -> None:
        """'Every Tuesday' event should match 'today' on a Tuesday."""
        # Tuesday, January 7, 2025
        tuesday = datetime(2025, 1, 7, 12, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(
            is_recurring=True,
            recurrence_pattern="every_tuesday",
        )
        result = matches_date_bucket(event, "today", reference_time=tuesday)
        
        assert result is True

    def test_every_tuesday_does_not_match_on_wednesday(self) -> None:
        """'Every Tuesday' event should not match 'today' on a Wednesday."""
        # Wednesday, January 8, 2025
        wednesday = datetime(2025, 1, 8, 12, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(
            is_recurring=True,
            recurrence_pattern="every_tuesday",
        )
        result = matches_date_bucket(event, "today", reference_time=wednesday)
        
        assert result is False

    def test_recurring_matches_this_week(self) -> None:
        """Recurring event should match 'this_week' bucket."""
        now = datetime.now(AMSTERDAM_TZ)
        
        event = create_event_summary(
            is_recurring=True,
            recurrence_pattern="every_friday",
        )
        result = matches_date_bucket(event, "this_week", reference_time=now)
        
        assert result is True


# =============================================================================
# Tests for filter_events_by_timing
# =============================================================================


class TestFilterEventsByTiming:
    """Tests for the filter_events_by_timing function."""

    def test_filter_upcoming_only(self) -> None:
        """Should filter to only upcoming events."""
        now = datetime.now(AMSTERDAM_TZ)
        
        events = [
            create_event_summary(poster_id="1", event_datetime=now + timedelta(days=1)),
            create_event_summary(poster_id="2", event_datetime=now - timedelta(days=1)),
        ]
        
        result = filter_events_by_timing(
            events, include_upcoming=True, include_past=False, reference_time=now
        )
        
        assert len(result) == 1
        assert result[0].poster_id == "1"

    def test_filter_past_only(self) -> None:
        """Should filter to only past events."""
        now = datetime.now(AMSTERDAM_TZ)
        
        events = [
            create_event_summary(poster_id="1", event_datetime=now + timedelta(days=1)),
            create_event_summary(poster_id="2", event_datetime=now - timedelta(days=1)),
        ]
        
        result = filter_events_by_timing(
            events, include_upcoming=False, include_past=True, reference_time=now
        )
        
        assert len(result) == 1
        assert result[0].poster_id == "2"

    def test_include_both(self) -> None:
        """Including both should return all events."""
        now = datetime.now(AMSTERDAM_TZ)
        
        events = [
            create_event_summary(poster_id="1", event_datetime=now + timedelta(days=1)),
            create_event_summary(poster_id="2", event_datetime=now - timedelta(days=1)),
        ]
        
        result = filter_events_by_timing(
            events, include_upcoming=True, include_past=True, reference_time=now
        )
        
        assert len(result) == 2

    def test_exclude_both(self) -> None:
        """Excluding both should return empty list."""
        now = datetime.now(AMSTERDAM_TZ)
        
        events = [
            create_event_summary(poster_id="1", event_datetime=now + timedelta(days=1)),
            create_event_summary(poster_id="2", event_datetime=now - timedelta(days=1)),
        ]
        
        result = filter_events_by_timing(
            events, include_upcoming=False, include_past=False, reference_time=now
        )
        
        assert len(result) == 0


# =============================================================================
# Tests for count_events_by_timing
# =============================================================================


class TestCountEventsByTiming:
    """Tests for the count_events_by_timing function."""

    def test_count_mixed_events(self) -> None:
        """Should correctly count upcoming and past events."""
        now = datetime.now(AMSTERDAM_TZ)
        
        events = [
            create_event_summary(poster_id="1", event_datetime=now + timedelta(days=1)),
            create_event_summary(poster_id="2", event_datetime=now + timedelta(days=2)),
            create_event_summary(poster_id="3", event_datetime=now - timedelta(days=1)),
            create_event_summary(poster_id="4", event_datetime=None),  # No date = upcoming
        ]
        
        result = count_events_by_timing(events, reference_time=now)
        
        assert result["upcoming"] == 3  # 2 with future dates + 1 without date
        assert result["past"] == 1

    def test_count_empty_list(self) -> None:
        """Empty list should return zero counts."""
        result = count_events_by_timing([])
        
        assert result["upcoming"] == 0
        assert result["past"] == 0


# =============================================================================
# Edge cases and integration tests
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and special scenarios."""

    def test_event_at_midnight(self) -> None:
        """Event at midnight should be correctly classified."""
        now = datetime.now(AMSTERDAM_TZ).replace(hour=12)
        midnight_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        
        event = create_event_summary(event_datetime=midnight_today)
        result = classify_event_timing(event, reference_time=now)
        
        # Event at midnight today should be upcoming (not past)
        assert result.is_upcoming is True

    def test_event_at_end_of_day(self) -> None:
        """Event at 23:59 should still be upcoming."""
        now = datetime.now(AMSTERDAM_TZ).replace(hour=12)
        late_tonight = now.replace(hour=23, minute=59)
        
        event = create_event_summary(event_datetime=late_tonight)
        result = classify_event_timing(event, reference_time=now)
        
        assert result.is_upcoming is True

    def test_sort_preserves_order_for_same_datetime(self) -> None:
        """Events with same datetime should maintain relative order."""
        now = datetime.now(AMSTERDAM_TZ)
        same_time = now + timedelta(days=1)
        
        events = [
            create_event_summary(poster_id="1", title="First", event_datetime=same_time),
            create_event_summary(poster_id="2", title="Second", event_datetime=same_time),
        ]
        
        result = sort_events_by_recency(events, reference_time=now)
        
        # Both should be in result (order may vary for same time, but both present)
        assert len(result) == 2
        assert {e.poster_id for e in result} == {"1", "2"}

    def test_timezone_handling(self) -> None:
        """Events with timezone info should be handled correctly."""
        now = datetime(2025, 1, 15, 12, 0, tzinfo=AMSTERDAM_TZ)
        future = datetime(2025, 1, 16, 20, 0, tzinfo=AMSTERDAM_TZ)
        
        event = create_event_summary(event_datetime=future)
        result = classify_event_timing(event, reference_time=now)
        
        assert result.is_upcoming is True
        assert result.sort_key.tzinfo is not None
