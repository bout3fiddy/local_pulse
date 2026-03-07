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
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

from local_pulse.shared.constants import MIN_WORD_LENGTH
from local_pulse.shared.entity_limits import MAX_CITY_NAME_LENGTH, MIN_CITY_NAME_LENGTH

DIRECT_CITY_FIELDS: tuple[str, ...] = ("city", "town", "village", "municipality", "locality")
ADDRESS_COMPONENT_FIELDS: tuple[str, ...] = ("addressComponents", "address_components")
COMPONENT_CITY_FIELDS: tuple[str, ...] = ("longText", "longName", "long_name")
ADDRESS_FIELDS: tuple[str, ...] = ("address", "formattedAddress")
LOCALITY_TYPE = "locality"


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
        return self._first_nonempty_string(
            self._iter_payload_values(venue_result, DIRECT_CITY_FIELDS)
        )

    def _extract_city_from_components(self, venue_result: dict[str, Any]) -> str | None:
        """Extract city from addressComponents or address_components."""
        for component in self._iter_address_components(venue_result):
            types = component.get("types")
            if not isinstance(types, list) or LOCALITY_TYPE not in types:
                continue
            city = self._first_nonempty_string(
                self._iter_payload_values(component, COMPONENT_CITY_FIELDS)
            )
            if city:
                return city
        return None

    def _parse_city_from_address(self, venue_result: dict[str, Any]) -> str | None:
        """Parse city from formatted address string."""
        address = self._first_nonempty_string(
            self._iter_payload_values(venue_result, ADDRESS_FIELDS)
        )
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

    @staticmethod
    def _first_nonempty_string(values: Iterable[Any]) -> str | None:
        for value in values:
            if not isinstance(value, str):
                continue
            normalized = value.strip()
            if normalized:
                return normalized
        return None

    @staticmethod
    def _iter_payload_values(payload: dict[str, Any], keys: Sequence[str]) -> Iterator[Any]:
        for key in keys:
            yield payload.get(key)

    def _iter_address_components(self, venue_result: dict[str, Any]) -> Iterator[dict[str, Any]]:
        for components in self._iter_payload_values(venue_result, ADDRESS_COMPONENT_FIELDS):
            if not isinstance(components, list) or not components:
                continue
            for component in components:
                if isinstance(component, dict):
                    yield component
            return
