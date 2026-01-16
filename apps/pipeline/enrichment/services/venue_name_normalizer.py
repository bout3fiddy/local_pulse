"""
Venue Name Normalizer - Single Responsibility for venue name operations.

Purpose:
    Handles all venue name normalization and city extraction operations.
    Pure functions with no external dependencies - stateless utility class.

Responsibilities:
    - Normalize venue names for comparison (punctuation, diacritics, whitespace)
    - Extract city from provider address components
    - Parse city from formatted address strings

Design Principles:
    - SRP: Only handles name/text transformation operations
    - Pure Functions: No side effects, same input = same output
"""

import re
import unicodedata
from typing import Any

from apps.shared.constants import (
    MAX_CITY_NAME_LENGTH,
    MIN_CITY_NAME_LENGTH,
    MIN_WORD_LENGTH,
)


class VenueNameNormalizer:
    """
    Stateless utility for venue name normalization and city extraction.

    All methods are pure functions that transform text without side effects.
    """

    def normalize_venue_name(self, name: str) -> str:
        """
        Normalize venue name for comparison.

        Removes punctuation, extra whitespace, and diacritics.

        @param name: Raw venue name
        @return: Normalized lowercase venue name
        """
        normalized = name.lower().strip()
        normalized = re.sub(r'[!?.\'"]+', "", normalized)

        # Strip diacritics (é → e, ñ → n, etc.)
        normalized = "".join(
            c for c in unicodedata.normalize("NFD", normalized) if unicodedata.category(c) != "Mn"
        )

        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    def extract_city_from_place(self, venue_result: dict[str, Any]) -> str | None:
        """
        Extract city name from venue result (provider-specific).

        @param venue_result: Venue result dict from provider
        @return: City name or None
        """
        direct_city = self._extract_city_from_direct_fields(venue_result)
        if direct_city:
            return direct_city

        # Try address components first (preferred)
        city = self._extract_city_from_components(venue_result)
        if city:
            return city

        # Fallback to parsing formatted address
        return self._parse_city_from_address(venue_result)

    def _extract_city_from_direct_fields(self, venue_result: dict[str, Any]) -> str | None:
        """Extract city from direct fields when present in venue payloads."""
        for key in ("city", "town", "village", "municipality", "locality"):
            value = venue_result.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def _extract_city_from_components(self, venue_result: dict[str, Any]) -> str | None:
        """Extract city from addressComponents or address_components."""
        address_components = venue_result.get("addressComponents", []) or venue_result.get(
            "address_components", []
        )
        if not address_components:
            return None

        for component in address_components:
            types = component.get("types", [])
            if isinstance(types, list) and "locality" in types:
                city = (
                    component.get("longText")
                    or component.get("longName")
                    or component.get("long_name")
                )
                if city:
                    return city

        return None

    def _parse_city_from_address(self, venue_result: dict[str, Any]) -> str | None:
        """Parse city from formatted address string."""
        address = venue_result.get("address", "") or venue_result.get("formattedAddress", "")
        if not address:
            return None

        parts = [p.strip() for p in address.split(",")]
        parts_to_check = parts[:-1] if len(parts) > 1 else parts

        for part in reversed(parts_to_check):
            words = part.split()
            # Skip parts with numbers (postal codes, street numbers)
            if any(any(c.isdigit() for c in word) for word in words):
                continue
            if words and words[0].isdigit():
                continue
            if len(part) <= MIN_WORD_LENGTH:
                continue
            if MIN_CITY_NAME_LENGTH < len(part) < MAX_CITY_NAME_LENGTH:
                return part

        return None
