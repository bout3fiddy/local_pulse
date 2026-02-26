"""Tests for field_validators - input validation utilities."""

from datetime import datetime, time, timezone

import pytest

from local_pulse.public_runtime.validators.field_validators import (
    ValidationError,
    validate_datetime,
    validate_door_time,
    validate_safe_url,
)


class TestValidateDoorTime:
    """Tests for validate_door_time function."""

    def test_valid_time_morning(self):
        result = validate_door_time("09:30")
        assert result == time(9, 30)

    def test_valid_time_evening(self):
        result = validate_door_time("19:00")
        assert result == time(19, 0)

    def test_valid_time_midnight(self):
        result = validate_door_time("00:00")
        assert result == time(0, 0)

    def test_valid_time_end_of_day(self):
        result = validate_door_time("23:59")
        assert result == time(23, 59)

    def test_valid_time_with_whitespace(self):
        result = validate_door_time("  19:30  ")
        assert result == time(19, 30)

    def test_empty_string_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_door_time("")
        assert "cannot be empty" in str(exc_info.value)
        assert exc_info.value.field == "door_time"

    def test_whitespace_only_raises(self):
        with pytest.raises(ValidationError):
            validate_door_time("   ")

    def test_invalid_format_no_colon_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_door_time("1930")
        assert "exactly one colon" in str(exc_info.value)

    def test_invalid_format_multiple_colons_raises(self):
        with pytest.raises(ValidationError):
            validate_door_time("19:30:00")

    def test_non_numeric_hours_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_door_time("ab:30")
        assert "must be numeric" in str(exc_info.value)

    def test_non_numeric_minutes_raises(self):
        with pytest.raises(ValidationError):
            validate_door_time("19:xy")

    def test_hours_out_of_range_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_door_time("25:00")
        assert "hours" in str(exc_info.value).lower()
        assert "0 and 23" in str(exc_info.value)

    def test_negative_hours_raises(self):
        with pytest.raises(ValidationError):
            validate_door_time("-1:00")

    def test_minutes_out_of_range_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_door_time("19:60")
        assert "minutes" in str(exc_info.value).lower()
        assert "0 and 59" in str(exc_info.value)

    def test_empty_hours_raises(self):
        with pytest.raises(ValidationError):
            validate_door_time(":30")

    def test_empty_minutes_raises(self):
        with pytest.raises(ValidationError):
            validate_door_time("19:")


class TestValidateDatetime:
    """Tests for validate_datetime function."""

    def test_valid_iso_with_z(self):
        result = validate_datetime("2024-01-15T19:30:00Z")
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
        assert result.hour == 19
        assert result.minute == 30

    def test_valid_iso_with_offset(self):
        result = validate_datetime("2024-01-15T19:30:00+01:00")
        assert result.year == 2024
        assert result.hour == 19

    def test_valid_iso_no_timezone(self):
        result = validate_datetime("2024-01-15T19:30:00")
        assert result.year == 2024
        assert result.hour == 19

    def test_empty_string_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_datetime("")
        assert "cannot be empty" in str(exc_info.value)
        assert exc_info.value.field == "event_datetime"

    def test_whitespace_only_raises(self):
        with pytest.raises(ValidationError):
            validate_datetime("   ")

    def test_invalid_format_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            validate_datetime("not-a-date")
        assert "Invalid datetime format" in str(exc_info.value)

    def test_partial_date_raises(self):
        with pytest.raises(ValidationError):
            validate_datetime("2024-01")

    def test_date_only_works(self):
        result = validate_datetime("2024-01-15")
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15


class TestValidationError:
    """Tests for ValidationError exception."""

    def test_message_and_field(self):
        error = ValidationError("Invalid value", field="test_field")
        assert error.message == "Invalid value"
        assert error.field == "test_field"
        assert str(error) == "Invalid value"

    def test_default_empty_field(self):
        error = ValidationError("Error message")
        assert error.field == ""


class TestValidateSafeUrl:
    """Tests for validate_safe_url function."""

    def test_valid_https_url(self) -> None:
        result = validate_safe_url("https://example.com/path")
        assert result == "https://example.com/path"

    def test_empty_url_raises(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            validate_safe_url("   ", field="ticketing_url")
        assert exc_info.value.field == "ticketing_url"
        assert "cannot be empty" in str(exc_info.value)

    def test_non_http_scheme_raises(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            validate_safe_url("ftp://example.com/file")
        assert "not allowed" in str(exc_info.value).lower()
