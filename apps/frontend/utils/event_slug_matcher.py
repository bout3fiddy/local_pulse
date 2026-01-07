"""Helpers for matching event slugs against database rows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from apps.frontend.services.slug_service import create_slug
from apps.frontend.utils.json_utils import parse_json_field
from apps.shared.constants import MIN_CITY_NAME_LENGTH as CONST_MIN_CITY_NAME_LENGTH
from apps.shared.locale_data import is_country_name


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


def row_matches_slug(row: Mapping[str, Any], city_slug: str, base_event_slug: str) -> bool:
    search_blob = parse_json_field(row.get("search_blob"))
    title = search_blob.get("title") if isinstance(search_blob, dict) else ""
    if not title:
        return False

    event_title_slug = create_slug(title)
    if event_title_slug != base_event_slug:
        return False

    if not city_slug:
        return True

    venue_city = extract_city_from_row(row, search_blob)
    if not venue_city:
        return False

    city_slug_check = create_slug(venue_city)
    return city_slug_check == city_slug
