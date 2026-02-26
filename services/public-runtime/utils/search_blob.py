"""Search blob parsing utilities."""

from __future__ import annotations

import logging
from datetime import datetime
from functools import lru_cache
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from local_pulse.shared.boundary_validators import BoundaryValidationError, parse_iso_datetime
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_default_tz() -> ZoneInfo:
    return ZoneInfo(settings.default_timezone)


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
            # Ignore malformed datetime-like values.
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


def _normalize_event_datetime(value: datetime) -> datetime:
    normalized = value if value.tzinfo is not None else value.replace(tzinfo=ZoneInfo("UTC"))
    return normalized.astimezone(get_default_tz())


def _parse_event_datetime_value(raw_value: Any, *, field: str) -> datetime | None:
    if not isinstance(raw_value, str) or not raw_value:
        return None

    try:
        parsed = parse_iso_datetime(raw_value, field=field)
    except BoundaryValidationError as exc:
        logger.debug("Could not parse %s '%s': %s", field, raw_value, exc)
        return None

    return _normalize_event_datetime(parsed)


def parse_event_datetime(search_blob: dict[str, Any]) -> datetime | None:
    return _parse_event_datetime_value(
        search_blob.get("event_datetime"),
        field="event_datetime",
    )


def parse_event_datetimes(search_blob: dict[str, Any]) -> list[datetime] | None:
    event_datetimes_raw = search_blob.get("event_datetimes")
    if not isinstance(event_datetimes_raw, list) or not event_datetimes_raw:
        return None

    converted_datetimes = []
    for index, raw_value in enumerate(event_datetimes_raw):
        parsed_value = _parse_event_datetime_value(
            raw_value,
            field=f"event_datetimes[{index}]",
        )
        if parsed_value is not None:
            converted_datetimes.append(parsed_value)

    if not converted_datetimes:
        return None

    deduped_datetimes = deduplicate_datetimes_by_date(converted_datetimes)
    return sorted(deduped_datetimes) if deduped_datetimes else None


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
]
