"""Helpers for matching event slugs against database rows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from local_pulse.public_runtime.services.slug_service import (
    EventSlugParts,
    is_slug_match,
    normalize_slug_candidate,
)
from local_pulse.public_runtime.utils.json_utils import parse_json_field
from local_pulse.shared.constants import MIN_CITY_NAME_LENGTH as CONST_MIN_CITY_NAME_LENGTH
from local_pulse.shared.locale_data import is_country_name


def extract_city_from_row(row: Mapping[str, Any], search_blob: dict[str, Any] | None) -> str | None:
    if isinstance(search_blob, dict):
        venue_city = search_blob.get("venue_city")
        if isinstance(venue_city, str) and len(venue_city.strip()) >= CONST_MIN_CITY_NAME_LENGTH:
            return venue_city.strip()

    venue_google_places_raw = row.get("venue_google_places_text")
    google_places = parse_json_field(venue_google_places_raw)
    if not isinstance(google_places, dict):
        return None

    address_components = google_places.get("addressComponents", [])
    if isinstance(address_components, list):
        for component in address_components:
            types = component.get("types", [])
            if "locality" in types:
                return (
                    component.get("longText")
                    or component.get("longName")
                    or component.get("long_name")
                )

    address_components_old = google_places.get("address_components", [])
    if isinstance(address_components_old, list):
        for component in address_components_old:
            types = component.get("types", [])
            if "locality" in types:
                return component.get("longText") or component.get("long_name")

    address = google_places.get("address", "") or google_places.get("formattedAddress", "")
    if isinstance(address, str) and address:
        parts = [part.strip() for part in address.split(",") if part.strip()]
        for part in parts[1:]:
            words = part.split()
            if words and any(char.isdigit() for char in words[0]):
                city_words = []
                for word in words:
                    if any(char.isdigit() for char in word):
                        continue
                    if len(word) <= CONST_MIN_CITY_NAME_LENGTH and word.isupper():
                        continue
                    city_words.append(word)
                if city_words and not is_country_name(city_words[0]):
                    return " ".join(city_words)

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
    title = search_blob.get("title") if isinstance(search_blob, dict) else ""
    if not title:
        return False

    if not is_slug_match(title, event_slug_parts.base_slug):
        return False

    normalized_city_slug = normalize_slug_candidate(city_slug)
    if not normalized_city_slug:
        return True

    venue_city = extract_city_from_row(row, search_blob)
    if not venue_city:
        return False

    return is_slug_match(venue_city, normalized_city_slug)
