"""
City Service - City extraction and color generation utilities.

Pure functions for extracting city names from Google Places data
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
MIN_CITY_NAME_LENGTH = 2  # Minimum valid city name length
MAX_CITY_NAME_LENGTH = 50  # Maximum valid city name length

__all__ = ["extract_city_from_google_places", "city_to_color"]


def extract_city_from_google_places(google_places: dict[str, Any]) -> str | None:
    """
    Extract city name from Google Places data.

    Tries multiple strategies to extract the city:
    1. addressComponents (New API format)
    2. address_components (old format)
    3. Parse from formatted address

    @type google_places: Dict[str, Any]
    @param google_places: Google Places data dict

    @rtype: Optional[str]
    @return: City name or None if not found
    """
    if not google_places or not isinstance(google_places, dict):
        logger.debug("extract_city_from_google_places: Invalid input - not a dict or None")
        return None

    logger.debug(
        f"extract_city_from_google_places: Starting extraction. Available keys: {list(google_places.keys())[:10]}"
    )

    venue_city = None

    # Strategy 1: Try addressComponents (New API format)
    address_components = google_places.get("addressComponents", [])
    # Initialize for later use in final logging block
    address_components_old: list[dict[str, Any]] = []
    logger.debug(
        f"extract_city_from_google_places: Strategy 1 - addressComponents count: {len(address_components)}"
    )
    if address_components:
        for i, component in enumerate(address_components):
            types = component.get("types", [])
            logger.debug(
                f"extract_city_from_google_places: Strategy 1 - component[{i}] types: {types}"
            )
            if isinstance(types, list) and "locality" in types:
                long_text = component.get("longText")
                long_name = component.get("longName")
                long_name_alt = component.get("long_name")
                short_text = component.get("shortText")
                short_name = component.get("shortName")
                logger.debug(
                    f"extract_city_from_google_places: Strategy 1 - Found locality! longText={long_text}, longName={long_name}, long_name={long_name_alt}, shortText={short_text}, shortName={short_name}"
                )
                venue_city = long_text or long_name or long_name_alt or short_text or short_name
                if venue_city:
                    logger.info(
                        f"extract_city_from_google_places: ✅ Strategy 1 SUCCESS - Extracted city '{venue_city}' from addressComponents"
                    )
                    break
        if not venue_city:
            logger.debug(
                f"extract_city_from_google_places: Strategy 1 FAILED - No locality found in {len(address_components)} components"
            )

    # Strategy 2: Try address_components (old format)
    if not venue_city:
        address_components_old = google_places.get("address_components", [])
        logger.debug(
            f"extract_city_from_google_places: Strategy 2 - address_components count: {len(address_components_old)}"
        )
        if address_components_old:
            for i, component in enumerate(address_components_old):
                types = component.get("types", [])
                logger.debug(
                    f"extract_city_from_google_places: Strategy 2 - component[{i}] types: {types}"
                )
                if isinstance(types, list) and "locality" in types:
                    long_text = component.get("longText")
                    long_name = component.get("long_name")
                    short_name = component.get("short_name")
                    logger.debug(
                        f"extract_city_from_google_places: Strategy 2 - Found locality! longText={long_text}, long_name={long_name}, short_name={short_name}"
                    )
                    venue_city = long_text or long_name or short_name
                    if venue_city:
                        logger.info(
                            f"extract_city_from_google_places: ✅ Strategy 2 SUCCESS - Extracted city '{venue_city}' from address_components"
                        )
                        break
            if not venue_city:
                logger.debug(
                    f"extract_city_from_google_places: Strategy 2 FAILED - No locality found in {len(address_components_old)} components"
                )

    # Strategy 3: Parse from formatted address (extract city part)
    if not venue_city:
        address = (
            google_places.get("address", "")
            or google_places.get("formattedAddress", "")
            or google_places.get("formatted_address", "")
        )
        logger.debug(
            f"extract_city_from_google_places: Strategy 3 - formatted address: '{address}'"
        )
        if address:
            # Handle "Street in City" format (e.g., "Rhoneweg 6 in Amsterdam")
            if " in " in address.lower():
                parts_in = address.split(" in ", 1)
                if len(parts_in) == ADDRESS_PARTS_COUNT:
                    city_part = parts_in[1].strip()
                    # Remove country if present (internationalized check)
                    city_words = []
                    for word in city_part.split():
                        if is_country_name(word):
                            continue
                        city_words.append(word)
                    if city_words:
                        venue_city = " ".join(city_words)
                        logger.info(
                            f"extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '{venue_city}' from 'in' format address"
                        )

            # Handle comma-separated formats
            if not venue_city:
                parts = [p.strip() for p in address.split(",")]
                # Typical formats:
                # "Street Address, Postal Code City, Country" (e.g., "Vredenburgkade 11, 3511 WC Utrecht")
                # "Street Address, City, Postal Code, Country"
                # "Street Address, City, Country"
                for _i, part in enumerate(parts[1:], start=1):
                    words = part.split()
                    if not words:
                        continue

                    # Check if this part starts with a postal code (digits or digits+letters)
                    # If so, extract city name that comes after the postal code
                    first_word = words[0]
                    if first_word.isdigit() or (
                        len(first_word) <= MAX_POSTAL_CODE_LENGTH
                        and any(c.isdigit() for c in first_word)
                    ):
                        # This part contains postal code - extract city from remaining words
                        city_words = []
                        for word in words[1:]:  # Skip postal code part
                            # Skip country codes (short uppercase)
                            if (
                                len(word) <= MAX_COUNTRY_CODE_LENGTH
                                and word.isupper()
                                and word.isalpha()
                            ):
                                continue
                            # Skip country names (internationalized check)
                            if is_country_name(word):
                                continue
                            city_words.append(word)
                        if city_words:
                            venue_city = " ".join(city_words)
                            logger.info(
                                f"extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '{venue_city}' from formatted address (postal code format, part: '{part}')"
                            )
                            break
                        continue

                    # If it's a known country name, skip (internationalized check)
                    if is_country_name(first_word) or first_word.lower() == "the":
                        logger.debug(
                            f"extract_city_from_google_places: Strategy 3 - Skipping country name part: '{part}'"
                        )
                        continue

                    # This looks like a city part - extract it
                    city_words = []
                    for word in words:
                        # Skip postal codes (all digits or digits+letters)
                        if word.isdigit() or (
                            len(word) <= MAX_POSTAL_CODE_LENGTH and any(c.isdigit() for c in word)
                        ):
                            continue
                        # Skip country codes (short uppercase)
                        if (
                            len(word) <= MAX_COUNTRY_CODE_LENGTH
                            and word.isupper()
                            and word.isalpha()
                        ):
                            continue
                        # Skip country names
                        if word.lower() in ["nl", "nederland", "netherlands"]:
                            continue
                        city_words.append(word)
                    if city_words:
                        venue_city = " ".join(city_words)
                        logger.info(
                            f"extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '{venue_city}' from formatted address (part: '{part}')"
                        )
                        break

                if not venue_city:
                    logger.debug(
                        f"extract_city_from_google_places: Strategy 3 FAILED - Could not extract city from address '{address}' (parts: {parts})"
                    )

    # Strategy 4: Try alternative field names
    if not venue_city:
        # Some APIs might store city directly
        city_direct = google_places.get("city")
        locality_direct = google_places.get("locality")
        admin_level_2 = google_places.get("administrative_area_level_2")
        logger.debug(
            f"extract_city_from_google_places: Strategy 4 - Direct fields: city={city_direct}, locality={locality_direct}, administrative_area_level_2={admin_level_2}"
        )
        venue_city = city_direct or locality_direct or admin_level_2
        if venue_city:
            logger.info(
                f"extract_city_from_google_places: ✅ Strategy 4 SUCCESS - Extracted city '{venue_city}' from direct field"
            )

    if not venue_city:
        logger.warning(
            "extract_city_from_google_places: ❌ ALL STRATEGIES FAILED - Could not extract city from Google Places data"
        )
        logger.debug(
            f"extract_city_from_google_places: Available keys: {list(google_places.keys())[:10]}"
        )
        # Log a sample of the data structure for debugging
        if address_components:
            logger.debug(
                f"extract_city_from_google_places: addressComponents sample: {address_components[0] if address_components else 'empty'}"
            )
        elif address_components_old:
            logger.debug(
                f"extract_city_from_google_places: address_components sample: {address_components_old[0] if address_components_old else 'empty'}"
            )
        address = (
            google_places.get("address", "")
            or google_places.get("formattedAddress", "")
            or google_places.get("formatted_address", "")
        )
        if address:
            logger.debug(f"extract_city_from_google_places: formatted address: {address}")

    return venue_city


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
