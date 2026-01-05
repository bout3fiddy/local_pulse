"""Search blob parsing utilities."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from apps.shared.constants import DEFAULT_TZ as DEFAULT_TZ_NAME
from apps.shared.locale_data import get_weekday_number

logger = logging.getLogger(__name__)

# Use configured default timezone from shared constants
DEFAULT_TZ = ZoneInfo(DEFAULT_TZ_NAME)


def deduplicate_datetimes_by_date(datetimes: list[Any]) -> list[Any]:
    if not datetimes:
        return []

    date_map: dict[tuple[int, int, int], Any] = {}

    for dt in datetimes:
        if dt is None:
            continue

        try:
            if hasattr(dt, "date") and callable(getattr(dt, "date", None)):
                date_obj = dt.date()
                date_key = (date_obj.year, date_obj.month, date_obj.day)
            elif hasattr(dt, "year") and hasattr(dt, "month") and hasattr(dt, "day"):
                date_key = (dt.year, dt.month, dt.day)
            else:
                continue
        except (AttributeError, TypeError):
            continue

        if date_key not in date_map or dt < date_map[date_key]:
            date_map[date_key] = dt

    return sorted(date_map.values())


def safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default

    if isinstance(value, int):
        return value

    if isinstance(value, float):
        return int(value)

    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default

        try:
            return int(float(value))
        except (ValueError, OverflowError):
            logger.debug("safe_int: Non-numeric string '%s', returning default %s", value, default)
            return default

    logger.debug("safe_int: Invalid type %s, returning default %s", type(value).__name__, default)
    return default


def get_search_blob_list(search_blob: dict[str, Any], key: str) -> list[str]:
    value = search_blob.get(key)
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str) and item]
    return []


def extract_participants(search_blob: dict[str, Any]) -> list[str]:
    participants = get_search_blob_list(search_blob, "artists")
    if participants:
        return participants
    return get_search_blob_list(search_blob, "participants")


def extract_event_type(search_blob: dict[str, Any]) -> str | None:
    event_type = search_blob.get("event_type")
    if isinstance(event_type, str) and event_type:
        return event_type
    type_tags = get_search_blob_list(search_blob, "type_tags")
    return type_tags[0] if type_tags else None


def extract_atmosphere_tags(search_blob: dict[str, Any]) -> list[str]:
    atmosphere_tags: list[str] = []
    for key in ("vibe_tags", "mood_tags", "style_tags"):
        atmosphere_tags.extend(get_search_blob_list(search_blob, key))
    if atmosphere_tags:
        return list(dict.fromkeys(atmosphere_tags))
    return get_search_blob_list(search_blob, "tags")


class SearchBlobFields(TypedDict):
    title: str | None
    venue_name: str | None
    venue_city: str | None
    venue_maps_url: str | None
    venue_place_id: str | None
    performers: list[str] | None
    genre_tags: list[str]
    event_type: str | None
    atmosphere_tags: list[str]
    is_recurring: bool
    recurrence_pattern: str | None
    is_multi_day: bool


def extract_search_blob_fields(search_blob: dict[str, Any]) -> SearchBlobFields:
    performers = extract_participants(search_blob)
    return {
        "title": search_blob.get("title"),
        "venue_name": search_blob.get("venue_name"),
        "venue_city": search_blob.get("venue_city"),
        "venue_maps_url": search_blob.get("venue_maps_url"),
        "venue_place_id": search_blob.get("venue_place_id"),
        "performers": performers if performers else None,
        "genre_tags": get_search_blob_list(search_blob, "genre_tags"),
        "event_type": extract_event_type(search_blob),
        "atmosphere_tags": extract_atmosphere_tags(search_blob),
        "is_recurring": search_blob.get("is_recurring", False),
        "recurrence_pattern": search_blob.get("recurrence_pattern"),
        "is_multi_day": search_blob.get("is_multi_day", False),
    }


def parse_event_datetime(search_blob: dict[str, Any]) -> datetime | None:
    event_datetime_str = search_blob.get("event_datetime")
    if not event_datetime_str:
        return None

    try:
        event_datetime = datetime.fromisoformat(event_datetime_str.replace("Z", "+00:00"))
        if event_datetime.tzinfo is None:
            event_datetime = event_datetime.replace(tzinfo=ZoneInfo("UTC"))
        # Convert to default timezone for display
        # In production, this should ideally use the event's local timezone
        return event_datetime.astimezone(DEFAULT_TZ)
    except (ValueError, TypeError) as exc:
        logger.debug("Could not parse event_datetime '%s': %s", event_datetime_str, exc)
        return None


def parse_event_datetimes(search_blob: dict[str, Any]) -> list[datetime] | None:
    event_datetimes_raw = search_blob.get("event_datetimes", [])
    if not event_datetimes_raw:
        return None

    converted_datetimes = []
    for date_str in event_datetimes_raw:
        if not date_str:
            continue
        try:
            dt_value = datetime.fromisoformat(date_str)
            if hasattr(dt_value, "tzinfo") and dt_value.tzinfo is None:
                dt_value = dt_value.replace(tzinfo=ZoneInfo("UTC"))
            if hasattr(dt_value, "astimezone"):
                # Convert to default timezone for display
                dt_value = dt_value.astimezone(DEFAULT_TZ)
            converted_datetimes.append(dt_value)
        except (ValueError, TypeError):
            continue

    if not converted_datetimes:
        return None

    deduped_datetimes = deduplicate_datetimes_by_date(converted_datetimes)
    return sorted(deduped_datetimes) if deduped_datetimes else None


def recurring_matches_bucket(
    recurrence_pattern: str | None,
    date_bucket: str,
    reference_time: datetime | None = None,
) -> bool:
    """
    Check if a recurring event pattern matches a date bucket.

    Supports weekday names in multiple languages via locale_data.
    """
    if not recurrence_pattern:
        return False

    if reference_time is None:
        reference_time = datetime.now(DEFAULT_TZ)
    today_weekday = reference_time.weekday()

    pattern_lower = recurrence_pattern.lower()

    if date_bucket == "today":
        # Check each word in the pattern for weekday names (multilingual)
        for word in pattern_lower.split():
            weekday_num = get_weekday_number(word)
            if weekday_num is not None and weekday_num == today_weekday:
                return True
        if "weekly" in pattern_lower:
            return True
    elif date_bucket in {"this_week", "next_week"}:
        # Any weekday mention or "weekly" matches week buckets
        if "weekly" in pattern_lower:
            return True
        # Check for any weekday name in the pattern
        for word in pattern_lower.split():
            if get_weekday_number(word) is not None:
                return True

    return False


# Backward-compatible aliases (legacy internal names)
_deduplicate_datetimes_by_date = deduplicate_datetimes_by_date
_safe_int = safe_int
_get_search_blob_list = get_search_blob_list
_extract_event_type = extract_event_type
_extract_atmosphere_tags = extract_atmosphere_tags
_extract_participants = extract_participants
_extract_search_blob_fields = extract_search_blob_fields
_parse_event_datetime = parse_event_datetime
_parse_event_datetimes = parse_event_datetimes
_recurring_matches_bucket = recurring_matches_bucket

__all__ = [
    "SearchBlobFields",
    "deduplicate_datetimes_by_date",
    "safe_int",
    "get_search_blob_list",
    "extract_participants",
    "extract_event_type",
    "extract_atmosphere_tags",
    "extract_search_blob_fields",
    "parse_event_datetime",
    "parse_event_datetimes",
    "recurring_matches_bucket",
]
