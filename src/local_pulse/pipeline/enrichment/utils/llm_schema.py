"""
LLM Schema Validation and Auto-Repair Utilities.

Purpose:
    Normalize and repair loosely formatted LLM JSON outputs so downstream
    code can rely on predictable shapes without heavy normalization logic.
"""

import logging
import re
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any, TypeAlias

logger = logging.getLogger(__name__)
MIN_LOCATION_TOKEN_LENGTH = 3

FieldNormalizer: TypeAlias = Callable[[Any], Any]
FieldDescriptor: TypeAlias = tuple[str, str, FieldNormalizer]


def _field_descriptor(
    target_key: str,
    normalizer: FieldNormalizer,
    *,
    source_key: str | None = None,
) -> FieldDescriptor:
    return (target_key, source_key or target_key, normalizer)


def _normalize_fields(
    source: Mapping[str, Any],
    descriptors: tuple[FieldDescriptor, ...],
) -> dict[str, Any]:
    normalized_fields: dict[str, Any] = {}
    for target_key, source_key, normalizer in descriptors:
        normalized_fields[target_key] = normalizer(source.get(source_key))
    return normalized_fields


def _normalize_nested_dict(
    value: Any,
    descriptors: tuple[FieldDescriptor, ...],
) -> dict[str, Any]:
    raw = _ensure_dict(value)
    normalized = dict(raw)
    normalized.update(_normalize_fields(raw, descriptors))
    return normalized


def _ensure_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _ensure_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _ensure_bool(value: Any, *, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "y", "1"}:
            return True
        if lowered in {"false", "no", "n", "0"}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _coerce_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def _coerce_optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _clamp(value: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
    return max(min_value, min(max_value, value))


def _normalize_for_match(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _build_location_candidates(location: str) -> list[str]:
    raw_location = location.strip()
    if not raw_location:
        return []

    split_candidates = [part.strip() for part in re.split(r"[,/|]", raw_location) if part.strip()]
    ordered = [raw_location, *split_candidates]

    seen: set[str] = set()
    candidates: list[str] = []
    for candidate in ordered:
        normalized = _normalize_for_match(candidate)
        if len(normalized) < MIN_LOCATION_TOKEN_LENGTH or normalized in seen:
            continue
        seen.add(normalized)
        candidates.append(candidate)
    return candidates


def _strip_redundant_location_from_title(title: str, location: str) -> str:
    cleaned_title = title.strip()
    if not cleaned_title:
        return ""

    candidates = _build_location_candidates(location)
    if not candidates:
        return cleaned_title

    loc_match = re.match(
        r"^(?P<base>.+?)\s+(?:at|@)\s+(?P<suffix>.+)$",
        cleaned_title,
        flags=re.IGNORECASE,
    )
    if not loc_match:
        return cleaned_title

    suffix = _normalize_for_match(loc_match.group("suffix"))
    if not suffix:
        return cleaned_title

    for candidate in candidates:
        normalized_candidate = _normalize_for_match(candidate)
        if (
            suffix == normalized_candidate
            or suffix.endswith(normalized_candidate)
            or normalized_candidate.endswith(suffix)
        ):
            return loc_match.group("base").rstrip(" -–—|,:").strip()

    return cleaned_title


def _normalize_is_recurring(value: Any) -> bool:
    return _ensure_bool(value, default=False)


def _normalize_is_safe(value: Any) -> bool:
    return _ensure_bool(value, default=True)


def _normalize_score(value: Any) -> float:
    return _clamp(_coerce_float(value, 0.0))


KNOWN_URL_KEYS: tuple[str, ...] = ("spotify", "bandcamp", "instagram", "website")


def _normalize_known_urls(value: Any) -> dict[str, Any]:
    known_urls = _ensure_dict(value)
    normalized = dict(known_urls)
    for key in KNOWN_URL_KEYS:
        normalized[key] = _ensure_str(known_urls.get(key))
    return normalized


def normalize_pricing(pricing: Any) -> dict[str, Any]:
    """Normalize pricing payloads to a predictable dict."""
    if isinstance(pricing, dict):
        normalized = dict(pricing)
        normalized["free"] = _ensure_bool(pricing.get("free"), default=False)
        normalized["min"] = _coerce_optional_float(pricing.get("min"))
        normalized["max"] = _coerce_optional_float(pricing.get("max"))
        normalized["amount"] = _coerce_optional_float(pricing.get("amount"))
        normalized["currency"] = _ensure_str(pricing.get("currency"))
        normalized["details"] = _ensure_str(pricing.get("details"))
        return normalized

    if pricing:
        return {
            "free": False,
            "min": None,
            "max": None,
            "amount": None,
            "currency": "",
            "details": _ensure_str(pricing),
        }

    return {
        "free": False,
        "min": None,
        "max": None,
        "amount": None,
        "currency": "",
        "details": "",
    }


EVENT_FIELD_DESCRIPTORS: tuple[FieldDescriptor, ...] = (
    _field_descriptor("description", _ensure_str),
    _field_descriptor("datetime", _ensure_str),
    _field_descriptor("datetimes", _ensure_list),
    _field_descriptor("schedule", _ensure_list),
    _field_descriptor("time_info", _ensure_list),
    _field_descriptor("performers", _ensure_list),
    _field_descriptor("is_recurring", _normalize_is_recurring),
    _field_descriptor("recurrence_pattern", _ensure_str),
    _field_descriptor("pricing", normalize_pricing),
)

ENTITY_FIELD_DESCRIPTORS: tuple[FieldDescriptor, ...] = (
    _field_descriptor("name", _ensure_str),
    _field_descriptor("entity_type", _ensure_str),
    _field_descriptor("event_role", _ensure_str),
    _field_descriptor("confidence", _normalize_score),
    _field_descriptor("importance_score", _normalize_score),
    _field_descriptor("insights", _ensure_str),
    _field_descriptor("search_query", _ensure_str),
    _field_descriptor("known_urls", _normalize_known_urls),
)

ORGANIZER_AGENT_CONTEXT_FIELD_DESCRIPTORS: tuple[FieldDescriptor, ...] = (
    _field_descriptor("overall_theme", _ensure_str),
    _field_descriptor("event_type", _ensure_str),
    _field_descriptor("visual_style", _ensure_str),
    _field_descriptor("target_audience", _ensure_str),
    _field_descriptor("search_context", _ensure_str),
    _field_descriptor("atmosphere_tags", _ensure_list),
    _field_descriptor("audience_tags", _ensure_list),
    _field_descriptor("notable_clues", _ensure_list),
    _field_descriptor("genre_hints", _ensure_list),
    _field_descriptor("movement_tags", _ensure_list),
    _field_descriptor("art_style_tags", _ensure_list),
)

WEBSITE_FIELD_DESCRIPTORS: tuple[FieldDescriptor, ...] = (
    _field_descriptor("url", _ensure_str),
    _field_descriptor("source", _ensure_str),
)

MODERATION_FIELD_DESCRIPTORS: tuple[FieldDescriptor, ...] = (
    _field_descriptor("is_safe", _normalize_is_safe),
    _field_descriptor("rejection_reason", _ensure_str),
    _field_descriptor("rejection_details", _ensure_str),
)


def _normalize_collection(
    raw: Mapping[str, Any],
    *,
    plural_key: str,
    singular_key: str,
    item_normalizer: Callable[[Any], dict[str, Any]],
) -> list[dict[str, Any]]:
    collection_raw = raw.get(plural_key)
    singular_raw = raw.get(singular_key)
    if collection_raw is None and isinstance(singular_raw, dict):
        collection_raw = [singular_raw]
    return [
        item_normalizer(item) for item in _ensure_list(collection_raw) if isinstance(item, dict)
    ]


def normalize_event(event: Any) -> dict[str, Any]:
    """Normalize a single event dictionary."""
    raw = event if isinstance(event, dict) else {}
    normalized = dict(raw)

    raw_title = _ensure_str(raw.get("title"))
    raw_location = _ensure_str(raw.get("location"))
    normalized["title"] = _strip_redundant_location_from_title(raw_title, raw_location)
    normalized["location"] = raw_location
    normalized.update(_normalize_fields(raw, EVENT_FIELD_DESCRIPTORS))

    if not normalized["datetime"] and raw.get("date"):
        normalized["datetime"] = _ensure_str(raw.get("date"))

    return normalized


def normalize_entity(entity: Any) -> dict[str, Any]:
    """Normalize a single entity dictionary."""
    raw = entity if isinstance(entity, dict) else {}
    normalized = dict(raw)
    normalized.update(_normalize_fields(raw, ENTITY_FIELD_DESCRIPTORS))

    return normalized


def normalize_organizer_agent_context(context: Any) -> dict[str, Any]:
    """Normalize organizer agent context payload."""
    raw = _ensure_dict(context)
    normalized = dict(raw)
    normalized.update(_normalize_fields(raw, ORGANIZER_AGENT_CONTEXT_FIELD_DESCRIPTORS))

    return normalized


def normalize_organizer_agent_response(data: Any) -> dict[str, Any]:
    """Normalize full organizer agent response payload."""
    raw = data if isinstance(data, dict) else {}
    normalized = dict(raw)

    events_list = _normalize_collection(
        raw,
        plural_key="events",
        singular_key="event",
        item_normalizer=normalize_event,
    )
    entities_list = _normalize_collection(
        raw,
        plural_key="entities",
        singular_key="entity",
        item_normalizer=normalize_entity,
    )

    normalized["vision_context"] = normalize_organizer_agent_context(raw.get("vision_context"))
    normalized["poster_text"] = _ensure_str(raw.get("poster_text"))
    normalized["events"] = events_list
    normalized["entities"] = entities_list
    normalized["website"] = _normalize_nested_dict(raw.get("website"), WEBSITE_FIELD_DESCRIPTORS)
    normalized["moderation"] = _normalize_nested_dict(
        raw.get("moderation"),
        MODERATION_FIELD_DESCRIPTORS,
    )

    return normalized


def log_organizer_agent_anomalies(organizer_result: dict[str, Any]) -> None:
    """Log soft warnings for likely organizer agent anomalies without mutating data."""
    events = organizer_result.get("events", [])
    if not isinstance(events, list):
        return

    now = datetime.now(timezone.utc)

    for event in events:
        if not isinstance(event, dict):
            continue

        dt_value = event.get("datetime")
        if isinstance(dt_value, str) and dt_value:
            try:
                parsed = datetime.fromisoformat(dt_value.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                if parsed < now:
                    logger.warning("Organizer agent datetime appears in the past: %s", dt_value)
            except ValueError:
                logger.warning("Organizer agent datetime is not valid ISO 8601: %s", dt_value)

        pricing = event.get("pricing", {})
        if isinstance(pricing, dict):
            for key in ("min", "max", "amount"):
                value = pricing.get(key)
                if value is not None and not isinstance(value, (int, float)):
                    logger.warning("Pricing field %s is non-numeric: %s", key, value)
