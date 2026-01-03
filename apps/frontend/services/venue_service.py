"""Venue lookup and update utilities for edit workflows."""

from __future__ import annotations

import json
import logging
from typing import Any

import asyncpg

from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.frontend.config import get_google_places_api_key
from apps.shared.constants import DEFAULT_REGION, DEFAULT_VENUE_CONFIDENCE, VENUE_ENTITY_TYPES

logger = logging.getLogger(__name__)


def _build_places_query(venue_name: str, venue_address: str) -> str:
    if venue_address:
        return f"{venue_name}, {venue_address}".strip(" ,")
    return venue_name


async def lookup_and_update_venue(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    venue_name: str,
    venue_address: str,
    place_id: str | None = None,
) -> dict[str, Any] | None:
    """
    Lookup venue using Google Places API and update entities table.

    @param conn: Database connection
    @param poster_id: UUID of the poster
    @param venue_name: Name of the venue
    @param venue_address: Address of the venue
    @param place_id: Optional Google Places place_id
    @return: Google Places data if found, None otherwise
    """
    api_key = get_google_places_api_key()
    if not api_key:
        logger.warning("Google Places API key not configured, skipping venue lookup")
        return None

    query = _build_places_query(venue_name.strip(), venue_address.strip())
    if not query:
        logger.warning("No venue query provided")
        return None

    extractor = GooglePlacesExtractor(api_key=api_key)

    # Region code is optional - Google Places will infer from query context
    # This avoids biasing results to a hardcoded region
    places = await extractor.search_places(
        query=query,
        max_results=1,
        region_code=DEFAULT_REGION,  # May be None - that's OK
    )

    if not places:
        logger.warning("No Google Places results for: %s", query)
        return None

    place = places[0]

    if place_id:
        place["id"] = place_id

    final_place_id = place_id or place.get("id")

    google_places_data = {
        "name": place.get("displayName", {}).get("text", venue_name)
        if isinstance(place.get("displayName"), dict)
        else (place.get("name") or venue_name),
        "address": place.get("formattedAddress", venue_address)
        if place.get("formattedAddress")
        else (place.get("address") or venue_address),
        "rating": place.get("rating"),
        "website": place.get("websiteUri") or place.get("website"),
        "phone": place.get("internationalPhoneNumber")
        or place.get("nationalPhoneNumber")
        or place.get("phone"),
        "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
        "place_id": final_place_id,
        "addressComponents": place.get("addressComponents", [])
        or place.get("address_components", []),
    }

    entity_name = google_places_data["name"]
    await conn.execute(
        """
        WITH deleted AS (
            DELETE FROM entities
            WHERE poster_id = $1
                AND entity_type = ANY($2)
            RETURNING poster_id
        )
        INSERT INTO entities (
            poster_id, name, entity_type, confidence,
            google_places, enriched_at, enrichment_version
        ) VALUES ($1, $3, $4, $5, $6, NOW(), 'v3_manual_edit')
        """,
        poster_id,
        list(VENUE_ENTITY_TYPES),
        entity_name,
        "Venue",
        DEFAULT_VENUE_CONFIDENCE,
        json.dumps(google_places_data),
    )

    logger.info("✅ Updated venue entity for poster %s: %s", poster_id, entity_name)
    return google_places_data
