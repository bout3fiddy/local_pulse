"""Tests for date_service - date/time detection utilities."""

import pytest

from apps.frontend.services.date_service import (
    contains_date_info,
    contains_time_info,
    separate_schedule_strings,
)


class TestContainsDateInfo:
    """Tests for contains_date_info function."""

    def test_empty_string_returns_false(self):
        assert contains_date_info("") is False
        assert contains_date_info("   ") is False

    def test_none_returns_false(self):
        assert contains_date_info(None) is False

    def test_english_day_names(self):
        assert contains_date_info("Saturday, December 13") is True
        assert contains_date_info("Friday night") is True
        assert contains_date_info("Sunday") is True

    def test_dutch_day_names(self):
        assert contains_date_info("Zaterdag 13 december") is True
        assert contains_date_info("Vrijdag 20 december") is True

    def test_french_month_names(self):
        assert contains_date_info("13 décembre") is True
        assert contains_date_info("Samedi 15 janvier") is True

    def test_german_month_names(self):
        assert contains_date_info("13. Dezember") is True
        assert contains_date_info("Freitag, 20. März") is True

    def test_date_patterns(self):
        assert contains_date_info("13/12/2024") is True
        assert contains_date_info("2024-12-13") is True
        assert contains_date_info("13-12-24") is True

    def test_year_detection(self):
        assert contains_date_info("2024") is True
        assert contains_date_info("Event in 2025") is True

    def test_pure_time_returns_false(self):
        assert contains_date_info("19:00") is False
        assert contains_date_info("7:30 PM") is False
        assert contains_date_info("20.00") is False

    def test_random_text_returns_false(self):
        assert contains_date_info("Hello world") is False
        assert contains_date_info("Some event") is False


class TestContainsTimeInfo:
    """Tests for contains_time_info function."""

    def test_empty_string_returns_false(self):
        assert contains_time_info("") is False
        assert contains_time_info("   ") is False

    def test_none_returns_false(self):
        assert contains_time_info(None) is False

    def test_colon_time_format(self):
        assert contains_time_info("19:00") is True
        assert contains_time_info("7:30") is True
        assert contains_time_info("23:59") is True

    def test_dot_time_format(self):
        assert contains_time_info("19.00") is True
        assert contains_time_info("20.30") is True

    def test_time_keywords_english(self):
        assert contains_time_info("Doors open at 7pm") is True
        assert contains_time_info("Support act") is True
        assert contains_time_info("Show starts") is True

    def test_time_keywords_dutch(self):
        assert contains_time_info("Deuren open") is True
        assert contains_time_info("Begint om 20:00") is True

    def test_time_keywords_french(self):
        assert contains_time_info("Portes ouvertes") is True
        assert contains_time_info("Commence à 21h") is True

    def test_random_text_returns_false(self):
        assert contains_time_info("Hello world") is False
        assert contains_time_info("Saturday") is False


class TestSeparateScheduleStrings:
    """Tests for separate_schedule_strings function."""

    def test_empty_list_returns_empty(self):
        result = separate_schedule_strings([])
        assert result == {"dates": [], "times": []}

    def test_none_returns_empty(self):
        result = separate_schedule_strings(None)
        assert result == {"dates": [], "times": []}

    def test_separates_dates_and_times(self):
        schedule = ["Saturday, December 13", "19:00"]
        result = separate_schedule_strings(schedule)

        assert "Saturday, December 13" in result["dates"]
        assert "19:00" in result["times"]

    def test_time_with_context_may_be_date(self):
        schedule = ["Doors open 18:00"]
        result = separate_schedule_strings(schedule)
        assert len(result["dates"]) + len(result["times"]) == 1

    def test_handles_mixed_content(self):
        schedule = ["Friday 20 December", "21:00 - 02:00", "Club Night"]
        result = separate_schedule_strings(schedule)

        assert "Friday 20 December" in result["dates"]
        assert len(result["dates"]) >= 1

    def test_filters_empty_strings(self):
        schedule = ["", "Saturday", "  ", "19:00"]
        result = separate_schedule_strings(schedule)

        assert "" not in result["dates"]
        assert "" not in result["times"]

    def test_handles_multilingual_schedule(self):
        schedule = ["Zaterdag 13 december", "Deuren: 20:00", "Dimanche 14 décembre"]
        result = separate_schedule_strings(schedule)

        assert len(result["dates"]) >= 2
