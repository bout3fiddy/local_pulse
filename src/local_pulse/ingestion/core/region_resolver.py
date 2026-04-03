"""Region resolution from location hints and venue data."""

from __future__ import annotations

from local_pulse.ingestion.core.venue_data import VenueData
from local_pulse.shared.enrichment_constants import UNKNOWN_REGION
from local_pulse.shared.locale_data import get_country_code


def derive_region(
    location_hint: str | None,
    venue_data: dict[str, str] | None,
) -> str:
    """Derive a region code from a location hint and/or venue data.

    Tries the location hint first, then the venue address, falling back
    to ``UNKNOWN_REGION`` when neither yields a country code.
    """
    candidates: list[str] = []
    if location_hint:
        candidates.append(location_hint)
    venue = VenueData.from_value(venue_data)
    if venue.address:
        candidates.append(venue.address)

    for candidate in candidates:
        region = extract_region_from_hint(candidate)
        if region:
            return region

    return UNKNOWN_REGION


def extract_region_from_hint(location_hint: str | None) -> str | None:
    """Extract a country code from a comma-separated location hint.

    Walks the comma-separated parts from right to left, returning the
    first part that resolves to a known country code.
    """
    if not location_hint:
        return None

    parts = [part.strip() for part in location_hint.split(",") if part.strip()]
    for part in reversed(parts):
        region = get_country_code(part)
        if region:
            return region

    return get_country_code(location_hint)
