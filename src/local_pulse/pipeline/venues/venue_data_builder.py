"""
Venue data normalization helpers.

Purpose:
    Normalize provider-specific place data (Google Places)
    into a shared venue data shape for storage and rendering.
"""

from typing import Any, TypedDict


class VenuePlaceSummary(TypedDict):
    name: str
    address: str
    place_id: str | None
    provider: str | None


def _clean_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _select_display_name(place: dict[str, Any], fallback_name: str | None) -> str:
    display_name = place.get("displayName")
    if isinstance(display_name, dict):
        name = _clean_text(display_name.get("text"))
        if name:
            return name

    for candidate in (
        _clean_text(display_name),
        _clean_text(place.get("name")),
        _clean_text(fallback_name),
    ):
        if candidate:
            return candidate
    return ""


def _extract_address(place: dict[str, Any]) -> str:
    return _clean_text(place.get("address")) or _clean_text(place.get("formattedAddress")) or ""


def _extract_editorial_summary(place: dict[str, Any]) -> str:
    editorial_summary = place.get("editorialSummary")
    if isinstance(editorial_summary, dict):
        return _clean_text(editorial_summary.get("text")) or ""
    return _clean_text(editorial_summary) or _clean_text(place.get("editorial_summary")) or ""


def _extract_provider(
    place: dict[str, Any],
    *,
    provider_override: str | None = None,
) -> str | None:
    return _clean_text(place.get("provider")) or _clean_text(provider_override)


def _select_phone(place: dict[str, Any]) -> str | None:
    return (
        place.get("internationalPhoneNumber")
        or place.get("phone_international")
        or place.get("phone")
        or place.get("phone_number")
    ) or None


def _select_website(place: dict[str, Any]) -> str | None:
    return (
        place.get("websiteUri")
        or place.get("website")
        or place.get("website_url")
        or place.get("url")
    ) or None


def _select_city(place: dict[str, Any]) -> str | None:
    return (
        _clean_text(place.get("city"))
        or _clean_text(place.get("town"))
        or _clean_text(place.get("village"))
        or _clean_text(place.get("municipality"))
        or _clean_text(place.get("locality"))
    )


def build_venue_suggestion_label(name: str | None, address: str | None) -> str:
    clean_name = _clean_text(name) or ""
    clean_address = _clean_text(address) or ""
    if clean_name and clean_address:
        return f"{clean_name} - {clean_address}"
    return clean_name or clean_address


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
    address = _extract_address(place)
    editorial_summary = _extract_editorial_summary(place)
    provider_value = _extract_provider(place, provider_override=provider)

    result: dict[str, Any] = {
        "name": name or (fallback_name or ""),
        "address": address,
        "rating": place.get("rating"),
        "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
        "phone": _select_phone(place),
        "website": _select_website(place),
        "addressComponents": place.get("addressComponents", []),
        "editorial_summary": editorial_summary or "",
        "user_rating_count": place.get("userRatingCount") or place.get("user_rating_count"),
    }

    place_id = place.get("id") or place.get("place_id")
    if place_id:
        result["place_id"] = place_id

    location = place.get("location")
    if isinstance(location, dict):
        result["location"] = location

    city = _select_city(place)
    if city:
        result["city"] = city

    if provider_value:
        result["provider"] = provider_value

    return result


def normalize_place_to_venue_summary(
    place: dict[str, Any],
    venue_entity: dict[str, Any] | None = None,
    *,
    provider: str | None = None,
) -> VenuePlaceSummary:
    """Normalize raw place payload into compact name/address/place identifier fields."""
    venue_data = build_venue_data(place, venue_entity=venue_entity, provider=provider)
    return {
        "name": _clean_text(venue_data.get("name")) or "",
        "address": _clean_text(venue_data.get("address")) or "",
        "place_id": _clean_text(venue_data.get("place_id")),
        "provider": _clean_text(venue_data.get("provider")) or _clean_text(provider),
    }
