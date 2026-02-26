"""Venue autocomplete lookup for publish flow."""

from __future__ import annotations

import logging
from typing import Any

from local_pulse.integrations.google_places.autocomplete import (
    GooglePlacesAutocompleteExtractor,
)
from local_pulse.pipeline.venues.venue_data_builder import (
    build_venue_suggestion_label,
    normalize_place_to_venue_summary,
)
from local_pulse.public_runtime.config import get_google_places_api_key
from local_pulse.shared.constants import VENUE_AUTOCOMPLETE_MAX_RESULTS
from local_pulse.shared.maps_url_builder import build_google_maps_url

logger = logging.getLogger(__name__)


def build_venue_suggestions(
    places: list[dict[str, Any]],
    provider: str | None,
) -> list[dict[str, Any]]:
    """Normalize provider places into autocomplete suggestions."""
    suggestions: list[dict[str, Any]] = []
    seen: set[str] = set()

    for place in places:
        if not isinstance(place, dict):
            continue

        venue_data = normalize_place_to_venue_summary(place, provider=provider)
        name = venue_data["name"]
        address = venue_data["address"]
        place_id = venue_data["place_id"]
        maps_url = build_google_maps_url(name or None, address or None, place_id)
        label = build_venue_suggestion_label(name, address)
        if not label:
            continue

        dedupe_key = label.lower()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        suggestions.append(
            {
                "name": name or None,
                "address": address,
                "label": label,
                "place_id": place_id,
                "google_maps_uri": maps_url,
                "provider": venue_data["provider"] or provider,
            }
        )

    return suggestions


async def fetch_venue_suggestions(
    *,
    query: str,
    max_results: int = VENUE_AUTOCOMPLETE_MAX_RESULTS,
) -> list[dict[str, Any]]:
    """
    Fetch venue autocomplete suggestions using Google Places.

    @param query: User search query
    @param max_results: Max results to return
    @return: Normalized suggestions list
    """
    api_key = get_google_places_api_key(warn_if_missing=True)
    if not api_key:
        logger.error("Google Places API key missing; venue autocomplete unavailable")
        raise RuntimeError("Venue autocomplete is unavailable: Google Places API key missing")

    extractor = GooglePlacesAutocompleteExtractor(api_key=api_key)
    places = await extractor.autocomplete(query=query, max_results=max_results)

    return build_venue_suggestions(places, "google_places")
