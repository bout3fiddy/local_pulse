"""Persistence helper for enriched entities."""

import json
import logging
from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.constants import DEFAULT_ENTITY_CONFIDENCE, ENRICHMENT_VERSION

logger = logging.getLogger(__name__)


class EnrichedEntityStore:
    """Persist enriched entities to the database."""

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self._db_pool = db_pool

    async def store_entities(
        self,
        poster_id: str,
        enriched_entities: list[dict[str, Any]],
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        if not enriched_entities:
            return

        if conn is None:
            async with self._db_pool.acquire() as conn_ctx, conn_ctx.transaction():
                await self._store_entities_with_conn(conn_ctx, poster_id, enriched_entities)
        else:
            await self._store_entities_with_conn(conn, poster_id, enriched_entities)

        logger.info("Stored %s enriched entities", len(enriched_entities))

    async def _store_entities_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        enriched_entities: list[dict[str, Any]],
    ) -> None:
        for entity in enriched_entities:
            social_media = entity.get("social_media", {})
            known_urls = entity.get("known_urls", {})
            if isinstance(known_urls, dict) and known_urls:
                social_media = {**known_urls, **social_media}

            await conn.execute(
                """
                    INSERT INTO entities (
                        poster_id, name, entity_type, confidence,
                        description, event_role, search_query,
                        social_media, spotify, soundcloud, google_places,
                        workflow_subject_key,
                        enriched_at, enrichment_version
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, NOW(), $13)
                    ON CONFLICT (poster_id, name, entity_type) DO UPDATE SET
                        confidence = EXCLUDED.confidence,
                        description = EXCLUDED.description,
                        event_role = EXCLUDED.event_role,
                        search_query = EXCLUDED.search_query,
                        social_media = EXCLUDED.social_media,
                        spotify = EXCLUDED.spotify,
                        soundcloud = EXCLUDED.soundcloud,
                        google_places = EXCLUDED.google_places,
                        workflow_subject_key = COALESCE(EXCLUDED.workflow_subject_key, entities.workflow_subject_key),
                        enriched_at = EXCLUDED.enriched_at,
                        enrichment_version = EXCLUDED.enrichment_version,
                        updated_at = NOW()
                """,
                poster_id,
                entity["name"],
                entity["entity_type"],
                entity.get("confidence", DEFAULT_ENTITY_CONFIDENCE),
                entity.get("description", ""),
                entity.get("event_role"),
                entity.get("search_query", ""),
                json.dumps(social_media),
                json.dumps(entity.get("spotify", {})),
                json.dumps(entity.get("soundcloud", {})),
                json.dumps(entity.get("google_places", {})),
                entity.get("workflow_subject_key"),
                ENRICHMENT_VERSION,
            )
