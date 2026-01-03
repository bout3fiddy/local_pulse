"""
Event Service - Event sorting, filtering, and business logic.

Pure functions for event processing that can be tested independently
of the web framework. Extracts business logic from route handlers.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from apps.frontend.models import EventSummary
from apps.shared.constants import DEFAULT_TZ as DEFAULT_TZ_NAME

logger = logging.getLogger(__name__)

# Use configured default timezone from shared constants
DEFAULT_TZ = ZoneInfo(DEFAULT_TZ_NAME)

__all__ = [
    "sort_events_by_recency",
    "build_active_filters",
    "classify_event_timing",
    "EventTiming",
    "ActiveFilters",
]


@dataclass
class EventTiming:
    """
    Result of classifying an event's timing.

    @type is_upcoming: bool
    @ivar is_upcoming: Whether the event is upcoming (today or later)

    @type is_past: bool
    @ivar is_past: Whether the event is in the past

    @type sort_key: datetime
    @ivar sort_key: The datetime to use for sorting
    """

    is_upcoming: bool
    is_past: bool
    sort_key: datetime


@dataclass
class ActiveFilters:
    """
    Active filter state for template rendering.

    @type filters: dict[str, Optional[str]]
    @ivar filters: Dictionary of filter name -> value

    @type has_active: bool
    @ivar has_active: Whether any filter is active
    """

    filters: dict[str, str | None]
    has_active: bool


def classify_event_timing(
    event: EventSummary,
    reference_time: datetime | None = None,
) -> EventTiming:
    """
    Classify an event as upcoming or past based on its datetime.

    Events without dates are treated as upcoming.

    @type event: EventSummary
    @param event: Event to classify

    @type reference_time: Optional[datetime]
    @param reference_time: Reference time for comparison (defaults to now)

    @rtype: EventTiming
    @return: Classification result with sort key
    """
    if reference_time is None:
        reference_time = datetime.now(DEFAULT_TZ)

    today_start = reference_time.replace(hour=0, minute=0, second=0, microsecond=0)

    # Default sort key for events without dates (sort to end of upcoming)
    max_datetime = datetime.max.replace(tzinfo=DEFAULT_TZ)

    if event.event_datetime:
        event_date = event.event_datetime.date()
        is_past = event_date < today_start.date()
        return EventTiming(
            is_upcoming=not is_past,
            is_past=is_past,
            sort_key=event.event_datetime,
        )

    # Events without dates are treated as upcoming
    return EventTiming(
        is_upcoming=True,
        is_past=False,
        sort_key=max_datetime,
    )


def sort_events_by_recency(
    events: list[EventSummary],
    reference_time: datetime | None = None,
) -> list[EventSummary]:
    """
    Sort events by recency: soonest upcoming first, then most recent past.

    Upcoming events (today or later) are sorted ascending by date (soonest first).
    Past events are sorted descending by date (most recent first).
    Events without dates are treated as upcoming and sorted to the end.

    @type events: list[EventSummary]
    @param events: List of events to sort

    @type reference_time: Optional[datetime]
    @param reference_time: Reference time for classification (defaults to now)

    @rtype: list[EventSummary]
    @return: Sorted list with upcoming events first, then past events
    """
    if not events:
        return []

    if reference_time is None:
        reference_time = datetime.now(DEFAULT_TZ)

    upcoming_events: list[tuple[datetime, EventSummary]] = []
    past_events: list[tuple[datetime, EventSummary]] = []

    for event in events:
        timing = classify_event_timing(event, reference_time)
        if timing.is_past:
            past_events.append((timing.sort_key, event))
        else:
            upcoming_events.append((timing.sort_key, event))

    # Sort upcoming ascending (soonest first)
    upcoming_events.sort(key=lambda x: x[0])

    # Sort past descending (most recent first)
    past_events.sort(key=lambda x: x[0], reverse=True)

    # Combine: upcoming first, then past
    result = [event for _, event in upcoming_events] + [event for _, event in past_events]

    logger.debug(
        f"Sorted {len(events)} events: {len(upcoming_events)} upcoming, {len(past_events)} past"
    )

    return result


def build_active_filters(
    city: str | None = None,
    event_type: str | None = None,
    genre: str | None = None,
    venue: str | None = None,
    date_bucket: str | None = None,
) -> ActiveFilters:
    """
    Build active filters dictionary from query parameters.

    Creates a structured representation of active filters for template rendering.

    @type city: Optional[str]
    @param city: City filter value

    @type event_type: Optional[str]
    @param event_type: Event type filter value

    @type genre: Optional[str]
    @param genre: Genre filter value (comma-separated for multi-select)

    @type venue: Optional[str]
    @param venue: Venue filter value

    @type date_bucket: Optional[str]
    @param date_bucket: Date bucket filter value

    @rtype: ActiveFilters
    @return: Active filters with has_active flag
    """
    filters = {
        "city": city,
        "event_type": event_type,
        "genre": genre,
        "venue": venue,
        "date_bucket": date_bucket,
    }

    has_active = any(v for v in filters.values())

    return ActiveFilters(filters=filters, has_active=has_active)


def get_week_bounds(
    reference_date: datetime,
    week_offset: int = 0,
) -> tuple[datetime, datetime]:
    """
    Get the start (Monday) and end (Sunday) of a week.

    @type reference_date: datetime
    @param reference_date: Reference date to calculate week from

    @type week_offset: int
    @param week_offset: Number of weeks to offset (0 = current week, 1 = next week)

    @rtype: tuple[datetime, datetime]
    @return: Tuple of (week_start, week_end) as datetime objects
    """
    # Get Monday of reference week
    days_since_monday = reference_date.weekday()
    monday = reference_date - timedelta(days=days_since_monday)
    monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)

    # Apply week offset
    if week_offset != 0:
        monday = monday + timedelta(weeks=week_offset)

    # Sunday is 6 days after Monday
    sunday = monday + timedelta(days=6)
    sunday = sunday.replace(hour=23, minute=59, second=59, microsecond=999999)

    return monday, sunday


def matches_date_bucket(
    event: EventSummary,
    date_bucket: str,
    reference_time: datetime | None = None,
) -> bool:
    """
    Check if an event matches a date bucket filter.

    Handles both regular events and recurring events.

    @type event: EventSummary
    @param event: Event to check

    @type date_bucket: str
    @param date_bucket: One of 'today', 'this_week', 'next_week', 'past'

    @type reference_time: Optional[datetime]
    @param reference_time: Reference time for comparison (defaults to now)

    @rtype: bool
    @return: True if event matches the date bucket
    """
    if reference_time is None:
        reference_time = datetime.now(DEFAULT_TZ)

    today_start = reference_time.replace(hour=0, minute=0, second=0, microsecond=0)

    # Handle recurring events
    if event.is_recurring and date_bucket in ("today", "this_week"):
        return _recurring_matches_bucket(event.recurrence_pattern, date_bucket, reference_time)

    # Collect all dates to check
    dates_to_check: list[Any] = []

    if event.event_datetime:
        dates_to_check.append(event.event_datetime.date())

    if event.event_datetimes:
        for dt in event.event_datetimes:
            if dt and hasattr(dt, "date"):
                dates_to_check.append(dt.date())

    if not dates_to_check:
        return False

    # Check bucket
    if date_bucket == "today":
        return any(d == today_start.date() for d in dates_to_check)

    if date_bucket == "this_week":
        week_start, week_end = get_week_bounds(today_start, week_offset=0)
        return any(week_start.date() <= d <= week_end.date() for d in dates_to_check)

    if date_bucket == "next_week":
        week_start, week_end = get_week_bounds(today_start, week_offset=1)
        return any(week_start.date() <= d <= week_end.date() for d in dates_to_check)

    if date_bucket == "past":
        return all(d < today_start.date() for d in dates_to_check)

    return False


def _recurring_matches_bucket(
    recurrence_pattern: str | None,
    date_bucket: str,
    reference_time: datetime,
) -> bool:
    """
    Check if a recurring event pattern matches a date bucket.

    @type recurrence_pattern: Optional[str]
    @param recurrence_pattern: Recurrence pattern (e.g., "every_tuesday", "weekly")

    @type date_bucket: str
    @param date_bucket: Date bucket ("today", "this_week", "next_week")

    @type reference_time: datetime
    @param reference_time: Reference time for comparison

    @rtype: bool
    @return: True if recurring event matches the bucket
    """
    if not recurrence_pattern:
        return False

    pattern_lower = recurrence_pattern.lower()
    today_weekday = reference_time.weekday()  # 0=Monday, 6=Sunday

    weekday_names = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }

    if date_bucket == "today":
        # Check if pattern matches today's weekday
        for day_name, day_num in weekday_names.items():
            if day_name in pattern_lower and today_weekday == day_num:
                return True
        # Weekly events match any day
        if "weekly" in pattern_lower:
            return True

    elif date_bucket in ("this_week", "next_week"):
        # Recurring events match week buckets if they occur on any weekday
        if "weekly" in pattern_lower:
            return True
        if any(day in pattern_lower for day in weekday_names):
            return True

    return False


def filter_events_by_timing(
    events: list[EventSummary],
    *,
    include_upcoming: bool = True,
    include_past: bool = True,
    reference_time: datetime | None = None,
) -> list[EventSummary]:
    """
    Filter events by their timing (upcoming vs past).

    @type events: list[EventSummary]
    @param events: Events to filter

    @type include_upcoming: bool
    @param include_upcoming: Whether to include upcoming events

    @type include_past: bool
    @param include_past: Whether to include past events

    @type reference_time: Optional[datetime]
    @param reference_time: Reference time for classification

    @rtype: list[EventSummary]
    @return: Filtered list of events
    """
    if include_upcoming and include_past:
        return events

    if not include_upcoming and not include_past:
        return []

    result = []
    for event in events:
        timing = classify_event_timing(event, reference_time)
        if timing.is_upcoming and include_upcoming or timing.is_past and include_past:
            result.append(event)

    return result


def count_events_by_timing(
    events: list[EventSummary],
    reference_time: datetime | None = None,
) -> dict[str, int]:
    """
    Count events by their timing classification.

    @type events: list[EventSummary]
    @param events: Events to count

    @type reference_time: Optional[datetime]
    @param reference_time: Reference time for classification

    @rtype: dict[str, int]
    @return: Dictionary with 'upcoming' and 'past' counts
    """
    upcoming = 0
    past = 0

    for event in events:
        timing = classify_event_timing(event, reference_time)
        if timing.is_upcoming:
            upcoming += 1
        else:
            past += 1

    return {"upcoming": upcoming, "past": past}
