"""
Field validators for edit endpoints.

@summary: Provides validation functions for common field types like
door_time, datetime, URLs, etc. Each validator raises ValidationError
with a user-friendly message on invalid input.
"""

import logging
from datetime import datetime
from datetime import time as dt_time

from local_pulse.shared.boundary_validators import (
    BoundaryValidationError,
    parse_iso_datetime,
    validate_http_url,
)
from local_pulse.shared.constants import MAX_HOURS, MAX_MINUTES, TIME_PARTS_COUNT

logger = logging.getLogger(__name__)


class ValidationError(Exception):
    """
    Exception raised when field validation fails.

    Contains a user-friendly error message suitable for HTTP 400 responses.

    @type message: str
    @ivar message: User-friendly error message

    @type field: str
    @ivar field: Name of the field that failed validation
    """

    def __init__(self, message: str, field: str = "") -> None:
        self.message = message
        self.field = field
        super().__init__(message)


def validate_door_time(value: str) -> dt_time:
    """
    Parse and validate door time in HH:MM format.

    @type value: str
    @param value: Time string in HH:MM format (e.g., '19:30')

    @rtype: datetime.time
    @return: Parsed time object

    @raise ValidationError: If format is invalid, empty, or out of range

    @example:
        >>> validate_door_time('19:30')
        datetime.time(19, 30)
        >>> validate_door_time('25:00')
        ValidationError: Invalid door_time hours: 25. Must be between 0 and 23.
    """
    # Validate non-empty string
    door_time_str = value.strip()
    if not door_time_str:
        raise ValidationError(
            "door_time cannot be empty. Expected format: HH:MM (e.g., '19:30')", field="door_time"
        )

    # Validate format: must have exactly one colon
    time_parts = door_time_str.split(":")
    if len(time_parts) != TIME_PARTS_COUNT:
        raise ValidationError(
            f"Invalid door_time format: '{value}'. Expected format: HH:MM (e.g., '19:30'). "
            "Must contain exactly one colon.",
            field="door_time",
        )

    # Validate both parts are non-empty
    hours_str = time_parts[0].strip()
    minutes_str = time_parts[1].strip()

    if not hours_str or not minutes_str:
        raise ValidationError(
            f"Invalid door_time format: '{value}'. Hours and minutes cannot be empty. "
            "Expected format: HH:MM (e.g., '19:30')",
            field="door_time",
        )

    # Validate both parts are numeric
    try:
        hours = int(hours_str)
        minutes = int(minutes_str)
    except ValueError as e:
        raise ValidationError(
            f"Invalid door_time format: '{value}'. Hours and minutes must be numeric. "
            "Expected format: HH:MM (e.g., '19:30')",
            field="door_time",
        ) from e

    # Validate range: hours 0-23, minutes 0-59
    if hours < 0 or hours > MAX_HOURS:
        raise ValidationError(
            f"Invalid door_time hours: {hours}. Must be between 0 and 23.", field="door_time"
        )
    if minutes < 0 or minutes > MAX_MINUTES:
        raise ValidationError(
            f"Invalid door_time minutes: {minutes}. Must be between 0 and 59.", field="door_time"
        )

    logger.debug(f"Validated door_time: {value} -> {hours:02d}:{minutes:02d}")
    return dt_time(hours, minutes)


def validate_datetime(value: str) -> datetime:
    """
    Parse and validate ISO datetime string.

    @type value: str
    @param value: ISO format datetime string (e.g., '2024-01-15T19:30:00Z')

    @rtype: datetime
    @return: Parsed datetime object with timezone info

    @raise ValidationError: If format is invalid or cannot be parsed

    @example:
        >>> validate_datetime('2024-01-15T19:30:00Z')
        datetime.datetime(2024, 1, 15, 19, 30, tzinfo=...)
    """
    if not value or not value.strip():
        raise ValidationError("event_datetime cannot be empty", field="event_datetime")

    try:
        dt = parse_iso_datetime(value, field="event_datetime")
        logger.debug(f"Validated datetime: {value} -> {dt}")
        return dt
    except BoundaryValidationError as e:
        raise ValidationError(
            f"Invalid datetime format: '{value}'. Expected ISO format (e.g., '2024-01-15T19:30:00Z'). "
            f"Error: {str(e)}",
            field="event_datetime",
        ) from e


def validate_safe_url(value: str, *, field: str = "url") -> str:
    """
    Parse and validate HTTP(S) URL with SSRF-safe checks.

    @type value: str
    @param value: URL string to validate

    @type field: str
    @param field: Field name for validation context

    @rtype: str
    @return: Normalized validated URL

    @raise ValidationError: If URL is empty, invalid, or unsafe
    """
    if not value or not value.strip():
        raise ValidationError(f"{field} cannot be empty", field=field)

    try:
        validated = validate_http_url(value, field=field, allow_local_urls=False)
        logger.debug("Validated %s URL: %s", field, validated)
        return validated
    except BoundaryValidationError as e:
        raise ValidationError(str(e), field=field) from e
