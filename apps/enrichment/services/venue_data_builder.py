"""
Venue data normalization helpers.

Purpose:
    Normalize provider-specific place data (Google Places)
    into a shared venue data shape for storage and rendering.
"""

from __future__ import annotations

from typing import Any


def _select_display_name(place: dict[str, Any], fallback_name: str | None) -> str:
    display_name = place.get("displayName")
    if isinstance(display_name, dict):
        name = display_name.get("text")
        if isinstance(name, str) and name.strip():
            return name.strip()
    if isinstance(display_name, str) and display_name.strip():
        return display_name.strip()

    name = place.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()

    if isinstance(fallback_name, str):
        return fallback_name.strip()
    return ""


def build_venue_data(
    place: dict[str, Any],
    venue_entity: dict[str, Any] | None = None,
    *,
    provider: str | None = None,
) -> dict[str, Any]:
    """
    Normalize provider-specific place data into a shared venue schema.

    @param place: Provider-specific place data
    @param venue_entity: Vision-derived venue entity (for name fallback)
    @param provider: Provider identifier override
    @return: Normalized venue data dictionary
    """
    fallback_name = venue_entity.get("name") if venue_entity else None
    name = _select_display_name(place, fallback_name)

    address = (
        place.get("address")
        or place.get("formattedAddress")
        or place.get("formatted_address")
        or ""
    )

    editorial_summary = place.get("editorialSummary")
    if isinstance(editorial_summary, dict):
        editorial_summary = editorial_summary.get("text", "")
    elif editorial_summary is None:
        editorial_summary = place.get("editorial_summary", "")

    provider_value = place.get("provider") or provider

    result: dict[str, Any] = {
        "name": name or (fallback_name or ""),
        "address": address,
        "rating": place.get("rating"),
        "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
        "phone": (
            place.get("internationalPhoneNumber")
            or place.get("phone_international")
            or place.get("phone")
            or place.get("phone_number")
        ),
        "website": (
            place.get("websiteUri")
            or place.get("website")
            or place.get("website_url")
            or place.get("url")
        ),
        "addressComponents": place.get("addressComponents", [])
        or place.get("address_components", []),
        "editorial_summary": editorial_summary or "",
        "user_rating_count": place.get("userRatingCount") or place.get("user_rating_count"),
    }

    place_id = place.get("id") or place.get("place_id")
    if place_id:
        result["place_id"] = place_id

    location = place.get("location")
    if isinstance(location, dict):
        result["location"] = location

    city = (
        place.get("city")
        or place.get("town")
        or place.get("village")
        or place.get("municipality")
        or place.get("locality")
    )
    if city:
        result["city"] = city

    if provider_value:
        result["provider"] = provider_value

    return result
