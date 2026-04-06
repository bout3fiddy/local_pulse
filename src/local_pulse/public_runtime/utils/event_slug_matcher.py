"""Helpers for matching event slugs against database rows."""

import html
from collections.abc import Mapping
from typing import Any

from local_pulse.public_runtime.services.slug_service import (
    EventSlugParts,
    is_slug_match,
    normalize_slug_candidate,
)
from local_pulse.public_runtime.utils.json_utils import parse_json_field
from local_pulse.shared.entity_limits import MIN_CITY_NAME_LENGTH as CONST_MIN_CITY_NAME_LENGTH


def extract_city_from_search_blob(search_blob: dict[str, Any] | None) -> str | None:
    if isinstance(search_blob, dict):
        venue_city = search_blob.get("venue_city")
        if isinstance(venue_city, str) and len(venue_city.strip()) >= CONST_MIN_CITY_NAME_LENGTH:
            return venue_city.strip()
    return None


def _coerce_event_slug_parts(value: EventSlugParts | str) -> EventSlugParts:
    if isinstance(value, EventSlugParts):
        return value
    return EventSlugParts(base_slug=value)


def row_matches_slug(
    row: Mapping[str, Any],
    city_slug: str,
    base_event_slug: EventSlugParts | str,
) -> bool:
    event_slug_parts = _coerce_event_slug_parts(base_event_slug)
    search_blob = parse_json_field(row.get("search_blob"))
    raw_title = search_blob.get("title") if isinstance(search_blob, dict) else ""
    if not isinstance(raw_title, str) or not raw_title:
        return False

    title_candidates = tuple(
        dict.fromkeys(candidate for candidate in (raw_title, html.unescape(raw_title)) if candidate)
    )
    if not any(
        is_slug_match(candidate, event_slug_parts.base_slug) for candidate in title_candidates
    ):
        return False

    normalized_city_slug = normalize_slug_candidate(city_slug)
    if not normalized_city_slug:
        return True

    venue_city = extract_city_from_search_blob(search_blob)
    if not venue_city:
        return False

    return is_slug_match(venue_city, normalized_city_slug)
