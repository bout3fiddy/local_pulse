"""Persistence helper for enriched entities."""

from __future__ import annotations

import json
import logging
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

ENRICHMENT_VERSION = "v3_deep_enrichment"
DEFAULT_CONFIDENCE = 0.9


class EnrichedEntityStore:
    """Persist enriched entities to the database."""

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self._db_pool = db_pool

    async def store_entities(
        self, poster_id: str, enriched_entities: list[dict[str, Any]]
    ) -> None:
        if not enriched_entities:
            return

        async with self._db_pool.acquire() as conn, conn.transaction():
            for entity in enriched_entities:
                await conn.execute(
                    """
                        INSERT INTO entities (
                            poster_id, name, entity_type, confidence,
                            description, event_role, search_query,
                            social_media, spotify, google_places,
                            enriched_at, enrichment_version
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, NOW(), $11)
                        ON CONFLICT (poster_id, name, entity_type) DO UPDATE SET
                            confidence = EXCLUDED.confidence,
                            description = EXCLUDED.description,
                            event_role = EXCLUDED.event_role,
                            search_query = EXCLUDED.search_query,
                            social_media = EXCLUDED.social_media,
                            spotify = EXCLUDED.spotify,
                            google_places = EXCLUDED.google_places,
                            enriched_at = EXCLUDED.enriched_at,
                            enrichment_version = EXCLUDED.enrichment_version,
                            updated_at = NOW()
                    """,
                    poster_id,
                    entity["name"],
                    entity["entity_type"],
                    entity.get("confidence", DEFAULT_CONFIDENCE),
                    entity.get("description", ""),
                    entity.get("event_role"),
                    entity.get("search_query", ""),
                    json.dumps(entity.get("social_media", {})),
                    json.dumps(entity.get("spotify", {})),
                    json.dumps(entity.get("google_places", {})),
                    ENRICHMENT_VERSION,
                )

        logger.info("Stored %s enriched entities", len(enriched_entities))
