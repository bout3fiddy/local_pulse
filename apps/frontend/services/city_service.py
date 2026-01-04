"""
City Service - City extraction and color generation utilities.

Pure functions for extracting city names from venue lookup data
and generating consistent colors for cities.
"""

import hashlib
import logging
from typing import Any

from apps.shared.locale_data import is_country_name

logger = logging.getLogger(__name__)

# Address parsing constants
ADDRESS_PARTS_COUNT = 2  # Expected parts when splitting "Street in City"
MAX_POSTAL_CODE_LENGTH = 6  # Maximum length for postal codes (e.g., "1234AB")
MAX_COUNTRY_CODE_LENGTH = 3  # Maximum length for country codes (e.g., "NL", "USA")

__all__ = ["extract_city_from_google_places", "city_to_color"]


def _extract_from_components(
    components: list[dict[str, Any]],
    *,
    name_keys: tuple[str, ...],
) -> str | None:
    for component in components:
        types = component.get("types", [])
        if isinstance(types, list) and "locality" in types:
            for key in name_keys:
                value = component.get(key)
                if value:
                    return value
    return None


def _looks_like_postal_code(value: str) -> bool:
    return value.isdigit() or (
        len(value) <= MAX_POSTAL_CODE_LENGTH and any(char.isdigit() for char in value)
    )


def _looks_like_country_code(value: str) -> bool:
    return len(value) <= MAX_COUNTRY_CODE_LENGTH and value.isupper() and value.isalpha()


def _filter_city_words(words: list[str]) -> list[str]:
    city_words: list[str] = []
    for word in words:
        cleaned = word.strip(",").strip()
        if not cleaned:
            continue
        if _looks_like_postal_code(cleaned):
            continue
        if _looks_like_country_code(cleaned):
            continue
        if is_country_name(cleaned):
            continue
        city_words.append(cleaned)
    return city_words


def _extract_from_formatted_address(address: str) -> str | None:
    if " in " in address.lower():
        parts_in = address.split(" in ", 1)
        if len(parts_in) == ADDRESS_PARTS_COUNT:
            city_words = _filter_city_words(parts_in[1].strip().split())
            if city_words:
                return " ".join(city_words)

    parts = [part.strip() for part in address.split(",") if part.strip()]
    for part in parts[1:]:
        words = part.split()
        if not words:
            continue

        first_word = words[0]
        if _looks_like_postal_code(first_word):
            city_words = _filter_city_words(words[1:])
            if city_words:
                return " ".join(city_words)
            continue

        if is_country_name(first_word) or first_word.lower() == "the":
            continue

        city_words = _filter_city_words(words)
        if city_words:
            return " ".join(city_words)

    return None


def _extract_from_direct_fields(google_places: dict[str, Any]) -> str | None:
    return (
        google_places.get("city")
        or google_places.get("town")
        or google_places.get("village")
        or google_places.get("municipality")
        or google_places.get("locality")
        or google_places.get("administrative_area_level_2")
    )


def extract_city_from_google_places(google_places: dict[str, Any]) -> str | None:
    """
    Extract city name from venue lookup data.

    Tries multiple strategies to extract the city:
    1. addressComponents (New Google Places format)
    2. address_components (old format)
    3. Parse from formatted address
    4. Direct city/town/village fields (OSM/Photon)

    @type google_places: Dict[str, Any]
    @param google_places: Venue lookup data dict

    @rtype: Optional[str]
    @return: City name or None if not found
    """
    if not google_places or not isinstance(google_places, dict):
        logger.debug("extract_city_from_google_places: Invalid input - not a dict or None")
        return None

    address_components = google_places.get("addressComponents", [])
    if isinstance(address_components, list):
        city = _extract_from_components(
            address_components,
            name_keys=("longText", "longName", "long_name", "shortText", "shortName"),
        )
        if city:
            logger.info(
                "extract_city_from_google_places: ✅ Strategy 1 SUCCESS - Extracted city '%s' from addressComponents",
                city,
            )
            return city

    address_components_old = google_places.get("address_components", [])
    if isinstance(address_components_old, list):
        city = _extract_from_components(
            address_components_old,
            name_keys=("longText", "long_name", "short_name"),
        )
        if city:
            logger.info(
                "extract_city_from_google_places: ✅ Strategy 2 SUCCESS - Extracted city '%s' from address_components",
                city,
            )
            return city

    address = (
        google_places.get("address", "")
        or google_places.get("formattedAddress", "")
        or google_places.get("formatted_address", "")
    )
    if isinstance(address, str) and address:
        city = _extract_from_formatted_address(address)
        if city:
            logger.info(
                "extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '%s' from formatted address",
                city,
            )
            return city

    city = _extract_from_direct_fields(google_places)
    if city:
        logger.info(
            "extract_city_from_google_places: ✅ Strategy 4 SUCCESS - Extracted city '%s' from direct field",
            city,
        )
        return city

    logger.warning(
        "extract_city_from_google_places: ❌ ALL STRATEGIES FAILED - Could not extract city from Google Places data"
    )
    logger.debug(
        "extract_city_from_google_places: Available keys: %s",
        list(google_places.keys())[:10],
    )

    return None


def city_to_color(city: str) -> str:
    """
    Generate a consistent color for a city using hash-based color generation.

    Uses MD5 hash to ensure same city always gets same color.
    Returns a color from a curated palette of distinct, readable colors.

    @type city: str
    @param city: City name

    @rtype: str
    @return: CSS color value (hex or color name)
    """
    if not city:
        return "#64748b"  # Default gray

    # Curated palette of distinct, vibrant colors
    color_palette = [
        "#8b5cf6",  # Purple (like music tag)
        "#06b6d4",  # Cyan (like art tag)
        "#10b981",  # Green
        "#f97316",  # Orange
        "#ec4899",  # Pink
        "#eab308",  # Yellow
        "#ef4444",  # Red
        "#3b82f6",  # Blue
        "#14b8a6",  # Teal
        "#f59e0b",  # Amber
        "#8b5cf6",  # Violet
        "#84cc16",  # Lime
    ]

    hash_value = int(hashlib.md5(city.encode(), usedforsecurity=False).hexdigest(), 16)

    # Select color from palette based on hash
    color_index = hash_value % len(color_palette)
    return color_palette[color_index]
