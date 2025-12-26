"""
Tests for Date Bucket Filtering Logic

Purpose:
    Tests the date bucket filtering logic to ensure events are correctly
    categorized into 'today', 'this_week', and 'next_week' buckets.

Test Coverage:
    - this_week includes full week (Monday-Sunday)
    - next_week starts the Monday after this week's Sunday
    - Edge cases: Monday, Sunday, week boundaries
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest


def compute_date_bucket_backend(event_date: datetime, today: datetime) -> str:
    """
    Backend date bucket computation logic (simplified for testing).

    @type event_date: datetime
    @param event_date: Event datetime in Europe/Amsterdam timezone

    @type today: datetime
    @param today: Today's datetime in Europe/Amsterdam timezone

    @rtype: str
    @return: Date bucket: 'today', 'this_week', 'next_week', or ''
    """
    today_start = today.replace(hour=0, minute=0, second=0, microsecond=0)
    event_date_only = event_date.date()
    today_date_only = today_start.date()

    # Today
    if event_date_only == today_date_only:
        return "today"

    # This week: Monday through Sunday of the current week
    today_weekday = today_start.weekday()  # 0=Monday, 5=Saturday, 6=Sunday
    days_since_monday = today_weekday
    monday = today_start - timedelta(days=days_since_monday)
    sunday = monday + timedelta(days=6)  # Sunday is 6 days after Monday

    if monday.date() <= event_date_only <= sunday.date():
        return "this_week"

    # Next week: Monday through Sunday of the week after this week
    monday_this_week = today_start - timedelta(days=days_since_monday)
    week_start = monday_this_week + timedelta(days=7)  # Monday of next week
    week_end = week_start + timedelta(days=6)  # Sunday of next week

    if week_start.date() <= event_date_only <= week_end.date():
        return "next_week"

    return ""


@pytest.mark.unit
class TestDateBucketFiltering:
    """Test date bucket computation logic."""

    def test_today_matches_today(self):
        """Test that today's date returns 'today' bucket."""
        amsterdam_tz = ZoneInfo("Europe/Amsterdam")
        today = datetime.now(amsterdam_tz)
        event = today.replace(hour=14, minute=30)

        result = compute_date_bucket_backend(event, today)
        assert result == "today"

    def test_this_week_includes_full_week(self):
        """Test that this_week includes Monday through Sunday (excluding today)."""
        amsterdam_tz = ZoneInfo("Europe/Amsterdam")
        # Monday, Dec 8, 2025
        monday = datetime(2025, 12, 8, 12, 0, tzinfo=amsterdam_tz)

        # Monday (same day as today) should return "today", not "this_week"
        monday_event = datetime(2025, 12, 8, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(monday_event, monday) == "today"

        # Tuesday should be in this_week (not today)
        tuesday_event = datetime(2025, 12, 9, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(tuesday_event, monday) == "this_week"

        # Sunday should also be in this_week
        sunday_event = datetime(2025, 12, 14, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(sunday_event, monday) == "this_week"

        # Saturday should also be in this_week
        saturday_event = datetime(2025, 12, 13, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(saturday_event, monday) == "this_week"

    def test_next_week_starts_after_this_week(self):
        """Test that next_week starts the Monday after this week's Sunday."""
        amsterdam_tz = ZoneInfo("Europe/Amsterdam")
        # Monday, Dec 8, 2025
        monday = datetime(2025, 12, 8, 12, 0, tzinfo=amsterdam_tz)

        # Next Monday (Dec 15) should be in next_week
        next_monday = datetime(2025, 12, 15, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(next_monday, monday) == "next_week"

        # Next Sunday (Dec 21) should also be in next_week
        next_sunday = datetime(2025, 12, 21, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(next_sunday, monday) == "next_week"

    def test_past_events_return_empty(self):
        """Test that past events don't match any bucket."""
        amsterdam_tz = ZoneInfo("Europe/Amsterdam")
        today = datetime(2025, 12, 8, 12, 0, tzinfo=amsterdam_tz)
        past_event = datetime(2025, 12, 7, 20, 0, tzinfo=amsterdam_tz)

        result = compute_date_bucket_backend(past_event, today)
        assert result == ""

    def test_sunday_as_today(self):
        """Test edge case when today is Sunday."""
        amsterdam_tz = ZoneInfo("Europe/Amsterdam")
        # Sunday, Dec 14, 2025
        sunday = datetime(2025, 12, 14, 12, 0, tzinfo=amsterdam_tz)

        # Sunday should be in this_week
        sunday_event = datetime(2025, 12, 14, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(sunday_event, sunday) == "today"

        # Monday of same week should be in this_week
        monday_same_week = datetime(2025, 12, 8, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(monday_same_week, sunday) == "this_week"

        # Next Monday should be in next_week
        next_monday = datetime(2025, 12, 15, 20, 0, tzinfo=amsterdam_tz)
        assert compute_date_bucket_backend(next_monday, sunday) == "next_week"
