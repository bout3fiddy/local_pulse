"""Venue lookup and update utilities for edit workflows."""

from __future__ import annotations

import json
import logging
from typing import Any

import asyncpg

from apps.enrichment.services.venue_data_builder import build_venue_data
from apps.shared.constants import DEFAULT_VENUE_CONFIDENCE, VENUE_ENTITY_TYPES
from apps.shared.maps_url_builder import build_google_maps_url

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
    Build venue data from user input and update entities table.

    @param conn: Database connection
    @param poster_id: UUID of the poster
    @param venue_name: Name of the venue
    @param venue_address: Address of the venue
    @param place_id: Optional Google Places place_id
    @return: Venue data if found, None otherwise
    """
    query = _build_places_query(venue_name.strip(), venue_address.strip())
    if not query and not place_id:
        logger.warning("No venue data provided")
        return None

    maps_url = build_google_maps_url(venue_name or None, venue_address or None, place_id)
    place = {
        "displayName": {"text": venue_name},
        "formattedAddress": venue_address,
        "id": place_id,
        "google_maps_uri": maps_url,
        "provider": "google_places_autocomplete",
    }

    venue_data = build_venue_data(
        place, {"name": venue_name}, provider="google_places_autocomplete"
    )

    entity_name = venue_data.get("name") or venue_name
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
        json.dumps(venue_data),
    )

    logger.info("✅ Updated venue entity for poster %s: %s", poster_id, entity_name)
    return venue_data
