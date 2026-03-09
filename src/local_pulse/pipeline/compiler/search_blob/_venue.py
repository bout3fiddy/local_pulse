"""Venue and city extraction from markdown content."""

from dataclasses import dataclass

from local_pulse.shared.locale_data import (
    ALL_STREET_INDICATORS,
    get_country_names_set,
)

from ._regex import SearchBlobRegex


@dataclass
class VenueInfo:
    """Venue information extracted from markdown."""

    name: str | None = None
    address: str | None = None


class VenueExtractor:
    """Extract venue fields from markdown."""

    def __init__(self, *, regex: type[SearchBlobRegex] = SearchBlobRegex) -> None:
        self._regex = regex

    def extract(self, content: str) -> VenueInfo:
        """Extract venue name and address."""
        match = self._regex.VENUE_PATTERN.search(content)
        if not match:
            return VenueInfo()

        venue_line = match.group(1).strip()
        link_match = self._regex.VENUE_LINK_PATTERN.search(venue_line)
        if link_match:
            venue_name = link_match.group(1).strip()
            address_part = venue_line[link_match.end() :].strip()
            address_part = self._regex.LEADING_COMMA_PATTERN.sub("", address_part)
            return VenueInfo(name=venue_name, address=address_part or None)

        parts = venue_line.split(",", 1)
        return VenueInfo(
            name=parts[0].strip(), address=parts[1].strip() if len(parts) > 1 else None
        )


class CityExtractor:
    """Extract city names from venue addresses."""

    MIN_CITY_NAME_LENGTH = 3

    def __init__(
        self,
        *,
        regex: type[SearchBlobRegex] = SearchBlobRegex,
        country_names: set[str] | None = None,
        street_indicators: set[str] | None = None,
    ) -> None:
        self._regex = regex
        self._country_names = country_names or get_country_names_set()
        self._street_indicators = street_indicators or ALL_STREET_INDICATORS

    def extract_city_from_address(self, address: str | None) -> str | None:
        """Extract city name from address string."""
        if not address:
            return None

        parts = [part.strip() for part in address.split(",")]
        for part in reversed(parts):
            city = self._extract_city_from_part(part)
            if city:
                return city

        return None

    def _extract_city_from_part(self, part: str) -> str | None:
        """Try to extract city name from a single address segment."""
        if not part:
            return None

        part_lower = part.lower()
        if part_lower in self._country_names:
            return None

        match = self._regex.POSTAL_PATTERN_NL.match(part)
        if match:
            city = match.group(1).strip()
            if city and len(city) > 1:
                return city

        match = self._regex.POSTAL_PATTERN_GENERIC.match(part)
        if match:
            city = match.group(1).strip()
            if city and len(city) > 1:
                return city

        words = part_lower.split()
        has_digits = any(any(char.isdigit() for char in word) for word in words)
        has_street_indicator = any(word in self._street_indicators for word in words)
        if has_digits or has_street_indicator or len(part) < self.MIN_CITY_NAME_LENGTH:
            return None

        return part
