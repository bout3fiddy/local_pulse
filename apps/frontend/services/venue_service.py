"""Venue lookup and update utilities for edit workflows."""

from __future__ import annotations

import json
import logging
from typing import Any

import asyncpg

from apps.enrichment.extractors.places_factory import PlacesProviderError, create_places_extractor
from apps.enrichment.services.venue_data_builder import build_venue_data
from apps.frontend.config import (
    get_google_places_api_key,
    get_photon_api_url,
    get_photon_language,
    get_photon_timeout_seconds,
    get_venue_provider,
)
from apps.shared.constants import DEFAULT_VENUE_CONFIDENCE, VENUE_ENTITY_TYPES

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
    Lookup venue using configured provider and update entities table.

    @param conn: Database connection
    @param poster_id: UUID of the poster
    @param venue_name: Name of the venue
    @param venue_address: Address of the venue
    @param place_id: Optional Google Places place_id
    @return: Venue data if found, None otherwise
    """
    provider = get_venue_provider()
    api_key = get_google_places_api_key(warn_if_missing=provider == "google_places")

    query = _build_places_query(venue_name.strip(), venue_address.strip())
    if not query:
        logger.warning("No venue query provided")
        return None

    try:
        extractor = create_places_extractor(
            provider,
            google_places_api_key=api_key,
            photon_api_url=get_photon_api_url(),
            photon_timeout_seconds=get_photon_timeout_seconds(),
            photon_language=get_photon_language(),
        )
    except PlacesProviderError as e:
        logger.warning("Venue lookup not configured: %s", e)
        return None

    if not extractor:
        logger.warning("No venue lookup provider available")
        return None

    places = await extractor.search_places(query=query, max_results=1)

    if not places:
        logger.warning("No venue lookup results for: %s", query)
        return None

    place = places[0]

    if place_id:
        place["place_id"] = place_id

    provider_value = getattr(getattr(extractor, "provider", None), "value", None)
    venue_data = build_venue_data(place, {"name": venue_name}, provider=provider_value)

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
