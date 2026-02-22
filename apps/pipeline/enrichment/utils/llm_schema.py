"""
LLM Schema Validation and Auto-Repair Utilities.

Purpose:
    Normalize and repair loosely formatted LLM JSON outputs so downstream
    code can rely on predictable shapes without heavy normalization logic.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)
MIN_LOCATION_TOKEN_LENGTH = 3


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

    raw_title = _ensure_str(raw.get("title"))
    raw_location = _ensure_str(raw.get("location"))
    normalized["title"] = _strip_redundant_location_from_title(raw_title, raw_location)
    normalized["description"] = _ensure_str(raw.get("description"))
    normalized["datetime"] = _ensure_str(raw.get("datetime"))
    if not normalized["datetime"] and raw.get("date"):
        normalized["datetime"] = _ensure_str(raw.get("date"))

    normalized["datetimes"] = _ensure_list(raw.get("datetimes"))
    normalized["schedule"] = _ensure_list(raw.get("schedule"))
    normalized["time_info"] = _ensure_list(raw.get("time_info"))
    normalized["location"] = raw_location
    normalized["performers"] = _ensure_list(raw.get("performers"))
    normalized["is_recurring"] = _ensure_bool(raw.get("is_recurring"), default=False)
    normalized["recurrence_pattern"] = _ensure_str(raw.get("recurrence_pattern"))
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
