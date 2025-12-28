"""Tests for the DateParser service - unified date parsing utilities."""

from datetime import date, datetime, timezone

import pytest

from apps.enrichment.utils.date_parser import (
    normalize_to_next_occurrence,
    parse_date_to_iso,
    parse_event_datetime,
    parse_event_datetimes,
    parse_multi_day_dates,
)


class TestNormalizeToNextOccurrence:
    """Tests for normalize_to_next_occurrence function."""

    def test_future_date_preserved(self) -> None:
        """Future dates should be returned as-is, trusting LLM extraction."""
        reference = date(2025, 12, 12)
        event_dt = datetime(2026, 1, 15, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.year == 2026
        assert result.month == 1
        assert result.day == 15

    def test_past_date_normalized_to_next_year(self) -> None:
        """Past dates should be normalized to next occurrence."""
        reference = date(2025, 12, 12)
        event_dt = datetime(2025, 1, 5, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.year == 2026
        assert result.month == 1
        assert result.day == 5

    def test_past_date_this_year_still_upcoming(self) -> None:
        """Past date whose this-year occurrence is still upcoming should stay this year."""
        reference = date(2025, 6, 1)
        event_dt = datetime(2024, 12, 25, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.year == 2025
        assert result.month == 12
        assert result.day == 25

    def test_feb_29_non_leap_year_becomes_feb_28(self) -> None:
        """Feb 29 on non-leap years should become Feb 28."""
        reference = date(2025, 1, 1)
        event_dt = datetime(2024, 2, 29, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.month == 2
        assert result.day == 28

    def test_timezone_preserved(self) -> None:
        """Original timezone should be preserved."""
        from datetime import timedelta

        cet = timezone(timedelta(hours=1))
        reference = date(2025, 12, 12)
        event_dt = datetime(2025, 1, 5, 20, 0, tzinfo=cet)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.tzinfo == cet

    def test_naive_datetime_gets_utc(self) -> None:
        """Naive datetimes should be assigned UTC timezone."""
        reference = date(2025, 12, 12)
        event_dt = datetime(2026, 1, 15, 20, 0)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.tzinfo == timezone.utc

    def test_today_is_not_normalized(self) -> None:
        """Today's date should not be normalized (it's not in the past)."""
        reference = date(2025, 6, 15)
        event_dt = datetime(2025, 6, 15, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        assert result.year == 2025
        assert result.month == 6
        assert result.day == 15


class TestParseDateToIso:
    """Tests for parse_date_to_iso function."""

    def test_simple_date(self) -> None:
        """Simple date string should parse to ISO format."""
        result = parse_date_to_iso("15 January 2025")

        assert result is not None
        assert "2025-01-15" in result

    def test_verbose_date(self) -> None:
        """Verbose date format should parse correctly."""
        result = parse_date_to_iso("Wednesday, January 15, 2025")

        assert result is not None
        assert "2025-01-15" in result

    def test_with_time(self) -> None:
        """Time string should be applied to the parsed date."""
        result = parse_date_to_iso("15 January 2025", "20:30")

        assert result is not None
        assert "20:30" in result

    def test_empty_string_returns_none(self) -> None:
        """Empty string should return None."""
        assert parse_date_to_iso("") is None

    def test_invalid_date_returns_none(self) -> None:
        """Invalid date string should return None."""
        assert parse_date_to_iso("not a date") is None


class TestParseMultiDayDates:
    """Tests for parse_multi_day_dates function."""

    def test_range_pattern(self) -> None:
        """Range pattern '15-17 January 2025' should parse to list of dates."""
        result = parse_multi_day_dates("15-17 January 2025")

        assert len(result) == 3
        assert "2025-01-15" in result
        assert "2025-01-16" in result
        assert "2025-01-17" in result

    def test_range_with_en_dash(self) -> None:
        """Range with en-dash '15–17 January 2025' should parse correctly."""
        result = parse_multi_day_dates("15–17 January 2025")

        assert len(result) == 3

    def test_list_pattern_comma(self) -> None:
        """List pattern '15, 16 January 2025' should parse correctly."""
        result = parse_multi_day_dates("15, 16 January 2025")

        assert len(result) == 2
        assert "2025-01-15" in result
        assert "2025-01-16" in result

    def test_list_pattern_ampersand(self) -> None:
        """List pattern '15 & 17 January 2025' should parse correctly."""
        result = parse_multi_day_dates("15 & 17 January 2025")

        assert len(result) == 2
        assert "2025-01-15" in result
        assert "2025-01-17" in result

    def test_single_date_fallback(self) -> None:
        """Single date should return list with one element."""
        result = parse_multi_day_dates("15 January 2025")

        assert len(result) == 1
        assert "2025-01-15" in result

    def test_empty_string_returns_empty_list(self) -> None:
        """Empty string should return empty list."""
        assert parse_multi_day_dates("") == []


class TestParseEventDatetime:
    """Tests for parse_event_datetime function."""

    def test_datetime_key_parsed(self) -> None:
        """Event with 'datetime' key should parse correctly."""
        event = {"datetime": "2025-01-15T20:00:00+00:00"}

        result = parse_event_datetime(event)

        assert result is not None
        assert result.month == 1
        assert result.day == 15

    def test_event_datetime_key_parsed(self) -> None:
        """Event with 'event_datetime' key should parse correctly."""
        event = {"event_datetime": "2025-01-15T20:00:00+00:00"}

        result = parse_event_datetime(event)

        assert result is not None
        assert result.month == 1
        assert result.day == 15

    def test_datetime_object_passed_through(self) -> None:
        """datetime object should be passed through (after normalization)."""
        dt = datetime(2025, 1, 15, 20, 0, tzinfo=timezone.utc)
        event = {"datetime": dt}

        result = parse_event_datetime(event)

        assert result is not None
        assert result.month == 1
        assert result.day == 15

    def test_missing_datetime_returns_none(self) -> None:
        """Missing datetime keys should return None."""
        event = {"title": "Event"}

        assert parse_event_datetime(event) is None

    def test_invalid_datetime_returns_none(self) -> None:
        """Invalid datetime string should return None."""
        event = {"datetime": "not a date"}

        assert parse_event_datetime(event) is None


class TestParseEventDatetimes:
    """Tests for parse_event_datetimes function."""

    def test_datetimes_array_parsed(self) -> None:
        """Array of datetime strings should be parsed."""
        event = {
            "datetimes": [
                "2025-01-15T20:00:00+00:00",
                "2025-01-16T20:00:00+00:00",
            ]
        }

        result = parse_event_datetimes(event, None)

        assert len(result) == 2

    def test_sorted_chronologically(self) -> None:
        """Datetimes should be sorted chronologically."""
        event = {
            "datetimes": [
                "2025-01-17T20:00:00+00:00",
                "2025-01-15T20:00:00+00:00",
                "2025-01-16T20:00:00+00:00",
            ]
        }

        result = parse_event_datetimes(event, None)

        assert result[0].day == 15
        assert result[1].day == 16
        assert result[2].day == 17

    def test_primary_datetime_used_when_array_empty(self) -> None:
        """Primary datetime should be used when array is empty."""
        primary = datetime(2025, 1, 15, 20, 0, tzinfo=timezone.utc)
        event: dict = {}

        result = parse_event_datetimes(event, primary)

        assert len(result) == 1
        assert result[0].day == 15

    def test_event_datetimes_key_works(self) -> None:
        """'event_datetimes' key (from DB) should work."""
        event = {
            "event_datetimes": [
                "2025-01-15T20:00:00+00:00",
            ]
        }

        result = parse_event_datetimes(event, None)

        assert len(result) == 1

    def test_invalid_entries_skipped(self) -> None:
        """Invalid datetime entries should be skipped."""
        event = {
            "datetimes": [
                "2025-01-15T20:00:00+00:00",
                "not a date",
                "2025-01-16T20:00:00+00:00",
            ]
        }

        result = parse_event_datetimes(event, None)

        assert len(result) == 2
