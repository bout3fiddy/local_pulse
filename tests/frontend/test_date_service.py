"""Tests for date_service."""

import pytest

from apps.frontend.services.date_service import (
    contains_date_info,
    contains_time_info,
    separate_schedule_strings,
)


class TestContainsDateInfo:
    """Tests for contains_date_info function."""

    def test_empty_string(self) -> None:
        """Empty string returns False."""
        assert contains_date_info("") is False

    def test_none_input(self) -> None:
        """None input returns False."""
        assert contains_date_info(None) is False  # type: ignore[arg-type]

    def test_whitespace_only(self) -> None:
        """Whitespace-only string returns False."""
        assert contains_date_info("   ") is False
        assert contains_date_info("\t\n") is False

    @pytest.mark.parametrize(
        "day_name",
        [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ],
    )
    def test_english_day_names(self, day_name: str) -> None:
        """English day names return True."""
        assert contains_date_info(day_name) is True

    @pytest.mark.parametrize(
        "day_name",
        [
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ],
    )
    def test_english_day_names_lowercase(self, day_name: str) -> None:
        """Lowercase English day names return True."""
        assert contains_date_info(day_name) is True

    @pytest.mark.parametrize(
        "day_string",
        [
            "maandag 25 december",
            "dinsdag 10 januari",
            "woensdag 15 februari",
            "donderdag 20 maart",
            "vrijdag 5 april",
            "zaterdag 12 mei",
            "zondag 8 juni",
        ],
    )
    def test_dutch_day_names_with_context(self, day_string: str) -> None:
        """Dutch day names with date context return True."""
        assert contains_date_info(day_string) is True

    @pytest.mark.parametrize(
        "day_string",
        [
            "lundi 25 décembre",
            "mardi 10 janvier",
            "mercredi 15 février",
            "jeudi 20 mars",
            "vendredi 5 avril",
            "samedi 12 mai",
            "dimanche 8 juin",
        ],
    )
    def test_french_day_names_with_context(self, day_string: str) -> None:
        """French day names with date context return True."""
        assert contains_date_info(day_string) is True

    @pytest.mark.parametrize(
        "month_name",
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
    )
    def test_english_month_names(self, month_name: str) -> None:
        """English month names return True."""
        assert contains_date_info(month_name) is True

    @pytest.mark.parametrize(
        "date_pattern",
        [
            "25/12/2024",
            "25-12-2024",
            "25.12.2024",
            "1/1/2025",
            "31-12-24",
            "15/06/25",
        ],
    )
    def test_date_patterns(self, date_pattern: str) -> None:
        """Date patterns (DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY) return True."""
        assert contains_date_info(date_pattern) is True

    @pytest.mark.parametrize("year", ["2024", "2025", "2023", "1999", "2030"])
    def test_year_mentions(self, year: str) -> None:
        """Year mentions return True."""
        assert contains_date_info(year) is True

    @pytest.mark.parametrize(
        "time_string",
        [
            "19:00",
            "7:30",
            "23:59",
            "00:00",
            "7 PM",
            "10 AM",
            "19.00",
            "7.30",
        ],
    )
    def test_pure_time_strings_return_false(self, time_string: str) -> None:
        """Pure time strings (HH:MM, HH.MM, H PM/AM) return False."""
        assert contains_date_info(time_string) is False

    @pytest.mark.parametrize(
        "mixed_string",
        [
            "Saturday, December 13, 2025 at 19:00",
            "Friday 20:00",
            "January 15 at 8 PM",
            "zaterdag 25 december 2024",
            "samedi 14 janvier à 20h",
        ],
    )
    def test_mixed_date_time_strings_return_true(self, mixed_string: str) -> None:
        """Mixed date/time strings return True (date takes precedence)."""
        assert contains_date_info(mixed_string) is True

    def test_full_date_string_english(self) -> None:
        """Full English date string returns True."""
        assert contains_date_info("Saturday, December 13") is True

    def test_date_with_number_and_month(self) -> None:
        """Date with number and month returns True."""
        assert contains_date_info("13 December") is True
        assert contains_date_info("December 13") is True
        assert contains_date_info("13 décembre") is True

    def test_non_date_text_returns_false(self) -> None:
        """Non-date text returns False."""
        assert contains_date_info("hello") is False
        assert contains_date_info("xyz") is False


class TestContainsTimeInfo:
    """Tests for contains_time_info function."""

    def test_empty_string(self) -> None:
        """Empty string returns False."""
        assert contains_time_info("") is False

    def test_none_input(self) -> None:
        """None input returns False."""
        assert contains_time_info(None) is False  # type: ignore[arg-type]

    def test_whitespace_only(self) -> None:
        """Whitespace-only string returns False."""
        assert contains_time_info("   ") is False
        assert contains_time_info("\t\n") is False

    @pytest.mark.parametrize(
        "time_pattern",
        [
            "19:00",
            "7:30",
            "23:59",
            "00:00",
            "9:00",
            "19.00",
            "7.30",
            "23.59",
        ],
    )
    def test_time_patterns(self, time_pattern: str) -> None:
        """Time patterns (HH:MM, HH.MM) return True."""
        assert contains_time_info(time_pattern) is True

    @pytest.mark.parametrize(
        "keyword",
        [
            "doors",
            "Doors",
            "DOORS",
            "support",
            "open",
            "act",
            "starts",
            "begins",
            "ends",
        ],
    )
    def test_english_time_keywords(self, keyword: str) -> None:
        """English time keywords return True."""
        assert contains_time_info(keyword) is True

    @pytest.mark.parametrize(
        "keyword",
        [
            "deuren",
            "openen",
            "begint",
            "eindigt",
        ],
    )
    def test_dutch_time_keywords(self, keyword: str) -> None:
        """Dutch time keywords return True."""
        assert contains_time_info(keyword) is True

    @pytest.mark.parametrize(
        "keyword",
        [
            "portes",
            "ouvre",
            "commence",
            "finit",
        ],
    )
    def test_french_time_keywords(self, keyword: str) -> None:
        """French time keywords return True."""
        assert contains_time_info(keyword) is True

    @pytest.mark.parametrize(
        "keyword",
        [
            "türen",
            "öffnet",
            "beginnt",
            "endet",
        ],
    )
    def test_german_time_keywords(self, keyword: str) -> None:
        """German time keywords return True."""
        assert contains_time_info(keyword) is True

    @pytest.mark.parametrize(
        "keyword",
        [
            "puertas",
            "abre",
            "comienza",
            "termina",
        ],
    )
    def test_spanish_time_keywords(self, keyword: str) -> None:
        """Spanish time keywords return True."""
        assert contains_time_info(keyword) is True

    @pytest.mark.parametrize(
        "text",
        [
            "hello world",
            "Event description",
            "Concert at venue",
            "DJ set",
            "Live music",
        ],
    )
    def test_pure_text_returns_false(self, text: str) -> None:
        """Pure text without time info returns False."""
        assert contains_time_info(text) is False

    def test_time_pattern_in_context(self) -> None:
        """Time patterns within context return True."""
        assert contains_time_info("Doors at 19:00") is True
        assert contains_time_info("Show starts 20.30") is True


class TestSeparateScheduleStrings:
    """Tests for separate_schedule_strings function."""

    def test_none_input(self) -> None:
        """None input returns empty dict with empty lists."""
        result = separate_schedule_strings(None)
        assert result == {"dates": [], "times": []}

    def test_empty_list(self) -> None:
        """Empty list returns empty dict with empty lists."""
        result = separate_schedule_strings([])
        assert result == {"dates": [], "times": []}

    def test_date_strings_go_to_dates(self) -> None:
        """Date strings are correctly categorized to 'dates' list."""
        schedule = ["Saturday, December 13", "January 2025", "25/12/2024"]
        result = separate_schedule_strings(schedule)

        assert "Saturday, December 13" in result["dates"]
        assert "January 2025" in result["dates"]
        assert "25/12/2024" in result["dates"]
        assert result["times"] == []

    def test_time_strings_go_to_times(self) -> None:
        """Time strings are correctly categorized to 'times' list."""
        schedule = ["19:00", "Doors open", "20.30"]
        result = separate_schedule_strings(schedule)

        assert "19:00" in result["times"]
        assert "Doors open" in result["times"]
        assert "20.30" in result["times"]
        assert result["dates"] == []

    def test_mixed_list_correctly_separated(self) -> None:
        """Mixed list is correctly separated into dates and times."""
        schedule = [
            "Saturday, December 13",
            "19:00",
            "January 2025",
            "Show starts",
        ]
        result = separate_schedule_strings(schedule)

        assert "Saturday, December 13" in result["dates"]
        assert "January 2025" in result["dates"]
        assert "19:00" in result["times"]
        assert "Show starts" in result["times"]

    def test_whitespace_strings_filtered(self) -> None:
        """Whitespace-only strings are filtered out."""
        schedule = ["Saturday", "   ", "", "\t", "19:00"]
        result = separate_schedule_strings(schedule)

        assert "Saturday" in result["dates"]
        assert "19:00" in result["times"]
        assert len(result["dates"]) == 1
        assert len(result["times"]) == 1

    def test_none_items_in_list_filtered(self) -> None:
        """None items in list are filtered out."""
        schedule = ["Saturday", None, "19:00"]  # type: ignore[list-item]
        result = separate_schedule_strings(schedule)

        assert "Saturday" in result["dates"]
        assert "19:00" in result["times"]
        assert len(result["dates"]) == 1
        assert len(result["times"]) == 1

    def test_non_string_items_filtered(self) -> None:
        """Non-string items in list are filtered out."""
        schedule = ["Saturday", 123, "19:00", {"key": "value"}]  # type: ignore[list-item]
        result = separate_schedule_strings(schedule)

        assert "Saturday" in result["dates"]
        assert "19:00" in result["times"]
        assert len(result["dates"]) == 1
        assert len(result["times"]) == 1

    def test_unrecognized_strings_default_to_dates(self) -> None:
        """Strings without date or time info default to dates."""
        schedule = ["Some random text", "Unknown format"]
        result = separate_schedule_strings(schedule)

        assert "Some random text" in result["dates"]
        assert "Unknown format" in result["dates"]
        assert result["times"] == []

    def test_multilingual_schedule(self) -> None:
        """Multilingual schedule strings are correctly separated."""
        schedule = [
            "zaterdag 25 december",
            "begint soon",
            "samedi 14 janvier",
            "commence bientot",
        ]
        result = separate_schedule_strings(schedule)

        assert "zaterdag 25 december" in result["dates"]
        assert "samedi 14 janvier" in result["dates"]
        assert "begint soon" in result["times"]
        assert "commence bientot" in result["times"]

    def test_time_keyword_without_pattern_goes_to_times(self) -> None:
        """Time keywords without HH:MM pattern still go to times."""
        schedule = ["Show starts soon", "begins shortly"]
        result = separate_schedule_strings(schedule)

        assert "Show starts soon" in result["times"]
        assert "begins shortly" in result["times"]
