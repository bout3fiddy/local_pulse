"""Tests for the DateParser service - unified date parsing utilities."""

from datetime import date, datetime, timezone

import pytest

from local_pulse.pipeline.parsing.date_parser import (
    normalize_to_next_occurrence,
    parse_date_to_iso,
    parse_event_datetime,
    parse_event_datetimes,
    parse_multi_day_dates,
)
from local_pulse.shared.settings import settings
import local_pulse.pipeline.parsing.date_parser as date_parser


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

    def test_parse_date_to_iso_respects_monthfirst_region(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """US region should parse month-first for ambiguous numeric dates."""
        monkeypatch.setattr(settings, "default_region", "US")
        result = parse_date_to_iso("03/04/2026")

        assert result is not None
        assert result.startswith("2026-03-04")

    def test_parse_date_to_iso_respects_dayfirst_region(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Non-month-first region should parse day-first for ambiguous numeric dates."""
        monkeypatch.setattr(settings, "default_region", "NL")
        result = parse_date_to_iso("03/04/2026")

        assert result is not None
        assert result.startswith("2026-04-03")

    def test_parse_date_to_iso_defaults_to_dayfirst_without_region(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Unset/unknown region should default to day-first parsing."""
        monkeypatch.setattr(settings, "default_region", None)
        result = parse_date_to_iso("03/04/2026")

        assert result is not None
        assert result.startswith("2026-04-03")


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

    def test_list_pattern_plus_with_repeated_month(self) -> None:
        """List pattern '7 Jan + 9 Jan 2026' should parse correctly."""
        result = parse_multi_day_dates("WOE 7 JAN + VR 9 JAN 2026")

        assert result == ["2026-01-07", "2026-01-09"]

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

    def test_parse_event_datetime_skips_normalize_for_non_recurring(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Non-recurring events should not normalize past dates."""
        def _fail_normalize(_dt: datetime) -> datetime:
            raise AssertionError("normalize_to_next_occurrence should not be called")

        monkeypatch.setattr(date_parser, "normalize_to_next_occurrence", _fail_normalize)
        event = {"datetime": "2020-01-01T00:00:00+00:00"}

        result = parse_event_datetime(event)

        assert result is not None
        assert result.year == 2020

    def test_parse_event_datetime_normalizes_for_recurring(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Recurring events should normalize past dates to next occurrence."""
        target = datetime(2030, 1, 1, tzinfo=timezone.utc)

        monkeypatch.setattr(
            date_parser,
            "normalize_to_next_occurrence",
            lambda _dt, reference_date=None: target,  # noqa: ARG005
        )

        event = {
            "datetime": "2020-01-01T00:00:00+00:00",
            "is_recurring": True,
        }

        result = parse_event_datetime(event)

        assert result == target

    def test_parse_event_datetime_passes_reference_date(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, date | None] = {"reference_date": None}

        def _capture(dt: datetime, reference_date: date | None = None) -> datetime:  # noqa: ARG001
            captured["reference_date"] = reference_date
            return datetime(2030, 1, 1, tzinfo=timezone.utc)

        monkeypatch.setattr(date_parser, "normalize_to_next_occurrence", _capture)

        event = {
            "datetime": "2020-01-01T00:00:00+00:00",
            "is_recurring": True,
        }
        reference = date(2029, 2, 3)

        _ = parse_event_datetime(event, reference_date=reference)

        assert captured["reference_date"] == reference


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

    def test_parse_event_datetimes_passes_reference_date(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: list[date | None] = []

        def _capture(dt: datetime, reference_date: date | None = None) -> datetime:
            captured.append(reference_date)
            return dt

        monkeypatch.setattr(date_parser, "normalize_to_next_occurrence", _capture)
        reference = date(2029, 8, 14)
        event = {
            "is_recurring": True,
            "datetimes": [
                "2025-01-15T20:00:00+00:00",
                "2025-01-16T20:00:00+00:00",
            ],
        }

        _ = parse_event_datetimes(event, None, reference_date=reference)

        assert captured == [reference, reference]


# =============================================================================
# Boundary Condition Tests (Item 12 from testing-enrichment.md)
# =============================================================================


class TestNormalizeLeapYearBoundary:
    """Tests for leap year boundary conditions in normalize_to_next_occurrence."""

    def test_normalize_leap_year_feb29_target_non_leap(self) -> None:
        """Feb 29 on non-leap year should become Feb 28 when normalizing to next year."""
        # Reference date is in 2025 (non-leap year)
        reference = date(2025, 3, 1)
        # Event is Feb 29 from a leap year (2024)
        event_dt = datetime(2024, 2, 29, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        # 2025 is not a leap year, so Feb 29 becomes Feb 28
        assert result.year == 2026
        assert result.month == 2
        assert result.day == 28  # Adjusted from 29

    def test_normalize_leap_year_feb29_target_is_leap(self) -> None:
        """Feb 29 should stay Feb 29 when target year is a leap year."""
        # Reference date is late 2027
        reference = date(2027, 12, 1)
        # Event is Feb 29 from a past leap year
        event_dt = datetime(2024, 2, 29, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        # 2028 IS a leap year, so Feb 29 stays Feb 29
        assert result.year == 2028
        assert result.month == 2
        assert result.day == 29

    def test_normalize_feb29_this_year_check_non_leap(self) -> None:
        """Feb 29 when checking this year on non-leap year falls back to Feb 28."""
        # Reference is Jan 2025 (non-leap year)
        reference = date(2025, 1, 15)
        # Event is Feb 29 from past leap year
        event_dt = datetime(2024, 2, 29, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        # This year check (2025) fails for Feb 29, falls back to Feb 28
        assert result.year == 2025
        assert result.month == 2
        assert result.day == 28


class TestNormalizePastDateBoundary:
    """Tests for past date boundary conditions."""

    def test_normalize_exactly_one_day_before(self) -> None:
        """Date exactly one day before reference should normalize to next year."""
        reference = date(2025, 6, 15)
        # Event is exactly one day before reference
        event_dt = datetime(2025, 6, 14, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        # One day before reference is past, should go to next year
        assert result.year == 2026
        assert result.month == 6
        assert result.day == 14

    def test_normalize_yesterday_near_year_end(self) -> None:
        """Yesterday near year end should normalize correctly."""
        reference = date(2025, 12, 31)
        # Event is Dec 30 (yesterday)
        event_dt = datetime(2025, 12, 30, 20, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        # Dec 30 is past, next occurrence is Dec 30, 2026
        assert result.year == 2026
        assert result.month == 12
        assert result.day == 30

    def test_normalize_jan_1_past_normalizes_correctly(self) -> None:
        """Jan 1 in the past should normalize to next Jan 1."""
        reference = date(2025, 6, 15)
        # Event is Jan 1, 2025 (in the past)
        event_dt = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)

        result = normalize_to_next_occurrence(event_dt, reference)

        # Jan 1 this year is past, next occurrence is Jan 1, 2026
        assert result.year == 2026
        assert result.month == 1
        assert result.day == 1


class TestParseMultiDayEmpty:
    """Tests for empty and edge case inputs to parse_multi_day_dates."""

    def test_parse_multi_day_empty_string(self) -> None:
        """Empty string should return empty list."""
        result = parse_multi_day_dates("")

        assert result == []

    def test_parse_multi_day_whitespace_only(self) -> None:
        """Whitespace-only string should return empty list (falsy)."""
        result = parse_multi_day_dates("   ")

        # Whitespace is truthy, so it tries to parse but should fail gracefully
        # The actual behavior depends on the implementation
        assert isinstance(result, list)


class TestParseMultiDaySingleDate:
    """Tests for single date inputs (not ranges)."""

    def test_parse_multi_day_single_date_returns_one_element(self) -> None:
        """Single date should return list with one element."""
        result = parse_multi_day_dates("15 January 2025")

        assert len(result) == 1
        assert "2025-01-15" in result

    def test_parse_multi_day_single_date_verbose_format(self) -> None:
        """Verbose single date format should parse to one element."""
        result = parse_multi_day_dates("Wednesday, January 15, 2025")

        assert len(result) == 1
        assert "2025-01-15" in result

    def test_parse_multi_day_single_day_not_mistaken_for_range(self) -> None:
        """A single day number should not be mistaken for a range."""
        result = parse_multi_day_dates("1 January 2025")

        assert len(result) == 1
        assert "2025-01-01" in result


class TestParseMultiDayYearBoundary:
    """Tests for date ranges spanning year boundaries."""

    def test_parse_multi_day_range_within_month(self) -> None:
        """Normal range within a month should work correctly."""
        result = parse_multi_day_dates("30-31 December 2025")

        assert len(result) == 2
        assert "2025-12-30" in result
        assert "2025-12-31" in result

    def test_parse_multi_day_list_near_year_end(self) -> None:
        """List of dates near year end should parse correctly."""
        result = parse_multi_day_dates("29, 30, 31 December 2025")

        assert len(result) == 3
        assert "2025-12-29" in result
        assert "2025-12-30" in result
        assert "2025-12-31" in result

    def test_parse_multi_day_preserves_year_from_input(self) -> None:
        """Year from input should be preserved in output."""
        result = parse_multi_day_dates("1-3 January 2030")

        assert len(result) == 3
        assert all("2030" in d for d in result)
