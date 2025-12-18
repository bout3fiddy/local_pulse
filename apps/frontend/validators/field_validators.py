"""
Field validators for edit endpoints.

@summary: Provides validation functions for common field types like
door_time, datetime, URLs, etc. Each validator raises ValidationError
with a user-friendly message on invalid input.
"""

import logging
from datetime import datetime, time as dt_time
from typing import Optional
from urllib.parse import urlparse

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
    
    def __init__(self, message: str, field: str = ""):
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
            "door_time cannot be empty. Expected format: HH:MM (e.g., '19:30')",
            field="door_time"
        )
    
    # Validate format: must have exactly one colon
    time_parts = door_time_str.split(':')
    if len(time_parts) != 2:
        raise ValidationError(
            f"Invalid door_time format: '{value}'. Expected format: HH:MM (e.g., '19:30'). "
            "Must contain exactly one colon.",
            field="door_time"
        )
    
    # Validate both parts are non-empty
    hours_str = time_parts[0].strip()
    minutes_str = time_parts[1].strip()
    
    if not hours_str or not minutes_str:
        raise ValidationError(
            f"Invalid door_time format: '{value}'. Hours and minutes cannot be empty. "
            "Expected format: HH:MM (e.g., '19:30')",
            field="door_time"
        )
    
    # Validate both parts are numeric
    try:
        hours = int(hours_str)
        minutes = int(minutes_str)
    except ValueError:
        raise ValidationError(
            f"Invalid door_time format: '{value}'. Hours and minutes must be numeric. "
            "Expected format: HH:MM (e.g., '19:30')",
            field="door_time"
        )
    
    # Validate range: hours 0-23, minutes 0-59
    if hours < 0 or hours > 23:
        raise ValidationError(
            f"Invalid door_time hours: {hours}. Must be between 0 and 23.",
            field="door_time"
        )
    if minutes < 0 or minutes > 59:
        raise ValidationError(
            f"Invalid door_time minutes: {minutes}. Must be between 0 and 59.",
            field="door_time"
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
        raise ValidationError(
            "event_datetime cannot be empty",
            field="event_datetime"
        )
    
    try:
        # Handle 'Z' suffix for UTC timezone
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        logger.debug(f"Validated datetime: {value} -> {dt}")
        return dt
    except ValueError as e:
        raise ValidationError(
            f"Invalid datetime format: '{value}'. Expected ISO format (e.g., '2024-01-15T19:30:00Z'). "
            f"Error: {str(e)}",
            field="event_datetime"
        )


def validate_url(value: str, field_name: str = "url", allow_empty: bool = True) -> Optional[str]:
    """
    Validate and normalize a URL.
    
    @type value: str
    @param value: URL string to validate
    
    @type field_name: str
    @param field_name: Name of the field for error messages (default: 'url')
    
    @type allow_empty: bool
    @param allow_empty: Whether empty strings are allowed (default: True)
    
    @rtype: Optional[str]
    @return: Normalized URL with protocol, or None if empty and allowed
    
    @raise ValidationError: If URL format is invalid
    
    @example:
        >>> validate_url('example.com')
        'https://example.com'
        >>> validate_url('https://example.com/path')
        'https://example.com/path'
    """
    if not value or not value.strip():
        if allow_empty:
            return None
        raise ValidationError(
            f"{field_name} cannot be empty",
            field=field_name
        )
    
    url = value.strip()
    
    # Add protocol if missing
    if not url.startswith(('http://', 'https://')):
        url = f'https://{url}'
    
    # Validate URL structure
    try:
        parsed = urlparse(url)
        if not parsed.netloc:
            raise ValidationError(
                f"Invalid {field_name} format: '{value}'. URL must have a valid domain.",
                field=field_name
            )
        
        # Basic domain validation
        if '.' not in parsed.netloc and parsed.netloc != 'localhost':
            raise ValidationError(
                f"Invalid {field_name} format: '{value}'. Domain '{parsed.netloc}' appears invalid.",
                field=field_name
            )
        
        logger.debug(f"Validated URL: {value} -> {url}")
        return url
        
    except Exception as e:
        if isinstance(e, ValidationError):
            raise
        raise ValidationError(
            f"Invalid {field_name} format: '{value}'. Error: {str(e)}",
            field=field_name
        )
