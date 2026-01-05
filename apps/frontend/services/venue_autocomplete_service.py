"""Venue autocomplete lookup for publish flow."""

from __future__ import annotations

import logging
from typing import Any

from apps.enrichment.extractors.google_places_autocomplete_extractor import (
    GooglePlacesAutocompleteExtractor,
)
from apps.enrichment.services.venue_data_builder import build_venue_data
from apps.frontend.config import get_google_places_api_key
from apps.shared.constants import VENUE_AUTOCOMPLETE_MAX_RESULTS
from apps.shared.maps_url_builder import build_google_maps_url

logger = logging.getLogger(__name__)


def _build_suggestion_label(name: str, address: str) -> str:
    if name and address:
        return f"{name} - {address}"
    return name or address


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

        venue_data = build_venue_data(place, {"name": place.get("name", "")}, provider=provider)
        name = (venue_data.get("name") or "").strip()
        address = (venue_data.get("address") or "").strip()
        place_id = venue_data.get("place_id")
        maps_url = build_google_maps_url(name or None, address or None, place_id)
        label = _build_suggestion_label(name, address)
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
                "provider": venue_data.get("provider") or provider,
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
        logger.warning("Google Places API key missing; venue autocomplete disabled")
        return []

    extractor = GooglePlacesAutocompleteExtractor(api_key=api_key)

    try:
        places = await extractor.autocomplete(query=query, max_results=max_results)
    except Exception as exc:
        # Autocomplete is best-effort; return empty suggestions on failures.
        logger.warning(
            "Venue autocomplete search failed for query '%s': %s",
            query,
            exc,
            exc_info=True,
        )
        return []

    return build_venue_suggestions(places, "google_places")
