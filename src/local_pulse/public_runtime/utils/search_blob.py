"""Search blob parsing utilities."""

import html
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
            return default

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
    return None


def extract_tags(search_blob: dict[str, Any]) -> list[str]:
    tags = get_search_blob_list(search_blob, "tags")
    if tags:
        return tags
    # Backward compat: old blobs stored tags in separate category keys
    merged: list[str] = []
    for key in ("vibe_tags", "mood_tags", "style_tags"):
        merged.extend(get_search_blob_list(search_blob, key))
    if merged:
        return list(dict.fromkeys(merged))
    return []


# Backward-compat alias so existing imports keep working.
extract_atmosphere_tags = extract_tags


class SearchBlobFields(TypedDict):
    title: str | None
    venue_name: str | None
    venue_city: str | None
    venue_maps_url: str | None
    performers: list[str] | None
    event_type: str | None
    tags: list[str]
    is_recurring: bool
    recurrence_pattern: str | None
    is_multi_day: bool


def _unescape(value: str | None) -> str | None:
    return html.unescape(value) if value else value


def extract_search_blob_fields(search_blob: dict[str, Any]) -> SearchBlobFields:
    performers = extract_participants(search_blob)
    return {
        "title": _unescape(search_blob.get("title")),
        "venue_name": _unescape(search_blob.get("venue_name")),
        "venue_city": _unescape(search_blob.get("venue_city")),
        "venue_maps_url": search_blob.get("venue_maps_url"),
        "performers": [_unescape(p) or p for p in performers] if performers else None,
        "event_type": _unescape(extract_event_type(search_blob)),
        "tags": extract_tags(search_blob),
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
    "get_default_tz",
    "safe_int",
    "get_search_blob_list",
    "extract_participants",
    "extract_event_type",
    "extract_tags",
    "extract_atmosphere_tags",
    "extract_search_blob_fields",
    "parse_event_datetime",
    "parse_event_datetimes",
]
