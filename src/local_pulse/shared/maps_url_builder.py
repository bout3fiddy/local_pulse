"""Helpers for building Google Maps URLs."""

from __future__ import annotations

from urllib.parse import quote_plus

from local_pulse.shared.settings import settings


def build_google_maps_url(
    place_name: str | None,
    address: str | None,
    place_id: str | None,
) -> str | None:
    """
    Build a Google Maps URL for a place selection.

    Uses the Maps URL "search" format with optional query_place_id for precision.

    @param place_name: Venue or place name
    @param address: Venue address
    @param place_id: Google Places place ID
    @return: Maps URL or None if no query value can be built
    """
    query_parts = [part.strip() for part in (place_name, address) if part and part.strip()]
    query_value = ", ".join(query_parts)
    if not query_value and place_id:
        query_value = place_id
    if not query_value:
        return None

    base = settings.google_maps_search_base_url.rstrip("/")
    query_encoded = quote_plus(query_value)
    url = f"{base}/?api=1&query={query_encoded}"

    if place_id:
        url = f"{url}&query_place_id={quote_plus(place_id)}"

    return url


__all__ = ["build_google_maps_url"]
