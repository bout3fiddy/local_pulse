"""
LLM Schema Validation and Auto-Repair Utilities.

Purpose:
    Normalize and repair loosely formatted LLM JSON outputs so downstream
    code can rely on predictable shapes without heavy normalization logic.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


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


def normalize_event(event: Any) -> dict[str, Any]:
    """Normalize a single event dictionary."""
    raw = event if isinstance(event, dict) else {}
    normalized = dict(raw)

    normalized["title"] = _ensure_str(raw.get("title"))
    normalized["description"] = _ensure_str(raw.get("description"))
    normalized["datetime"] = _ensure_str(raw.get("datetime"))
    if not normalized["datetime"] and raw.get("date"):
        normalized["datetime"] = _ensure_str(raw.get("date"))

    normalized["datetimes"] = _ensure_list(raw.get("datetimes"))
    normalized["schedule"] = _ensure_list(raw.get("schedule"))
    normalized["time_info"] = _ensure_list(raw.get("time_info"))
    normalized["location"] = _ensure_str(raw.get("location"))
    normalized["performers"] = _ensure_list(raw.get("performers"))
    normalized["is_recurring"] = _ensure_bool(raw.get("is_recurring"), default=False)
    normalized["recurrence_pattern"] = _ensure_str(raw.get("recurrence_pattern"))
    normalized["is_series"] = _ensure_bool(raw.get("is_series"), default=False)
    normalized["series_name"] = _ensure_str(raw.get("series_name"))
    normalized["pricing"] = normalize_pricing(raw.get("pricing"))

    return normalized


def normalize_entity(entity: Any) -> dict[str, Any]:
    """Normalize a single entity dictionary."""
    raw = entity if isinstance(entity, dict) else {}
    normalized = dict(raw)

    normalized["name"] = _ensure_str(raw.get("name"))
    normalized["entity_type"] = _ensure_str(raw.get("entity_type"))
    normalized["confidence"] = _clamp(_coerce_float(raw.get("confidence"), 0.0))
    normalized["importance_score"] = _clamp(_coerce_float(raw.get("importance_score"), 0.0))
    normalized["insights"] = _ensure_str(raw.get("insights"))
    normalized["search_query"] = _ensure_str(raw.get("search_query"))

    known_urls = _ensure_dict(raw.get("known_urls"))
    normalized["known_urls"] = {
        **known_urls,
        "spotify": _ensure_str(known_urls.get("spotify")),
        "bandcamp": _ensure_str(known_urls.get("bandcamp")),
        "instagram": _ensure_str(known_urls.get("instagram")),
        "website": _ensure_str(known_urls.get("website")),
    }

    return normalized


def normalize_vision_context(context: Any) -> dict[str, Any]:
    """Normalize vision_context payload."""
    raw = _ensure_dict(context)
    normalized = dict(raw)

    normalized["overall_theme"] = _ensure_str(raw.get("overall_theme"))
    normalized["event_type"] = _ensure_str(raw.get("event_type"))
    normalized["visual_style"] = _ensure_str(raw.get("visual_style"))
    normalized["target_audience"] = _ensure_str(raw.get("target_audience"))
    normalized["search_context"] = _ensure_str(raw.get("search_context"))

    normalized["atmosphere_tags"] = _ensure_list(raw.get("atmosphere_tags"))
    normalized["audience_tags"] = _ensure_list(raw.get("audience_tags"))
    normalized["notable_clues"] = _ensure_list(raw.get("notable_clues"))
    normalized["genre_hints"] = _ensure_list(raw.get("genre_hints"))
    normalized["movement_tags"] = _ensure_list(raw.get("movement_tags"))
    normalized["art_style_tags"] = _ensure_list(raw.get("art_style_tags"))

    return normalized


def normalize_vision_response(data: Any) -> dict[str, Any]:
    """Normalize full vision response payload."""
    raw = data if isinstance(data, dict) else {}
    normalized = dict(raw)

    events_raw = raw.get("events")
    if events_raw is None and isinstance(raw.get("event"), dict):
        events_raw = [raw.get("event")]
    events_list = [
        normalize_event(item) for item in _ensure_list(events_raw) if isinstance(item, dict)
    ]

    entities_raw = raw.get("entities")
    if entities_raw is None and isinstance(raw.get("entity"), dict):
        entities_raw = [raw.get("entity")]
    entities_list = [
        normalize_entity(item) for item in _ensure_list(entities_raw) if isinstance(item, dict)
    ]

    website_raw = _ensure_dict(raw.get("website"))
    moderation_raw = _ensure_dict(raw.get("moderation"))

    normalized["vision_context"] = normalize_vision_context(raw.get("vision_context"))
    normalized["poster_text"] = _ensure_str(raw.get("poster_text"))
    normalized["events"] = events_list
    normalized["entities"] = entities_list
    normalized["website"] = {
        **website_raw,
        "url": _ensure_str(website_raw.get("url")),
        "source": _ensure_str(website_raw.get("source")),
    }
    normalized["moderation"] = {
        **moderation_raw,
        "is_safe": _ensure_bool(moderation_raw.get("is_safe"), default=True),
        "rejection_reason": _ensure_str(moderation_raw.get("rejection_reason")),
        "rejection_details": _ensure_str(moderation_raw.get("rejection_details")),
    }

    return normalized


def log_vision_anomalies(vision: dict[str, Any]) -> None:
    """Log soft warnings for likely vision anomalies without mutating data."""
    events = vision.get("events", [])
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
                    logger.warning("Vision datetime appears in the past: %s", dt_value)
            except ValueError:
                logger.warning("Vision datetime is not valid ISO 8601: %s", dt_value)

        pricing = event.get("pricing", {})
        if isinstance(pricing, dict):
            for key in ("min", "max", "amount"):
                value = pricing.get(key)
                if value is not None and not isinstance(value, (int, float)):
                    logger.warning("Pricing field %s is non-numeric: %s", key, value)


def normalize_consolidation_response(data: Any) -> dict[str, Any]:
    """Normalize consolidation response payload."""
    raw = data if isinstance(data, dict) else {}
    normalized = dict(raw)

    normalized["is_relevant"] = _ensure_bool(raw.get("is_relevant"), default=False)
    normalized["confidence"] = _clamp(_coerce_float(raw.get("confidence"), 0.0))
    normalized["consolidated_description"] = _ensure_str(raw.get("consolidated_description"))

    key_facts = raw.get("key_facts")
    if isinstance(key_facts, list):
        normalized["key_facts"] = [str(item) for item in key_facts if item is not None]
    elif key_facts:
        normalized["key_facts"] = [_ensure_str(key_facts)]
    else:
        normalized["key_facts"] = []

    filtered_data = _ensure_dict(raw.get("filtered_data"))
    normalized["filtered_data"] = {
        **filtered_data,
        "spotify": _ensure_dict(filtered_data.get("spotify")),
        "social_media": _ensure_dict(filtered_data.get("social_media")),
        "google_places": _ensure_dict(filtered_data.get("google_places")),
    }
    normalized["rejection_reason"] = _ensure_str(raw.get("rejection_reason"))
    normalized["domain_match"] = _ensure_str(raw.get("domain_match"))

    if raw.get("event_role") is not None:
        normalized["event_role"] = _ensure_str(raw.get("event_role"))

    return normalized


def _find_entity_index_by_name(name: str, original_entities: list[dict[str, Any]]) -> int | None:
    if not name:
        return None
    name_lower = name.strip().lower()
    for idx, entity in enumerate(original_entities):
        entity_name = entity.get("name")
        if isinstance(entity_name, str) and entity_name.strip().lower() == name_lower:
            return idx
    return None


def normalize_batch_consolidation_response(
    data: Any, original_entities: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Normalize batch consolidation payload and merge with originals."""
    if not isinstance(data, list):
        return []

    normalized_entities: list[dict[str, Any]] = []

    for item in data:
        if not isinstance(item, dict):
            continue

        index = item.get("index")
        if not isinstance(index, int):
            candidate_name = item.get("name") or item.get("entity_name")
            if isinstance(candidate_name, str):
                index = _find_entity_index_by_name(candidate_name, original_entities)

        if not isinstance(index, int) or index < 0 or index >= len(original_entities):
            logger.warning("Skipping consolidation item with invalid index: %s", item.get("index"))
            continue

        normalized_item = normalize_consolidation_response(item)
        normalized_item["index"] = index

        original = original_entities[index]
        merged = {**original, **normalized_item}
        normalized_entities.append(merged)

    return normalized_entities
