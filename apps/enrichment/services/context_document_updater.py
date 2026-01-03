"""Context document persistence helpers for enrichment."""

from __future__ import annotations

import logging
from typing import Any

import asyncpg

from apps.enrichment.context.context_document import append_spotify_section

logger = logging.getLogger(__name__)


class ContextDocumentUpdater:
    """Append enrichment sections and persist context documents."""

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self._db_pool = db_pool

    async def append_spotify_sections(
        self,
        *,
        poster_id: str,
        context_document: str,
        enriched_entities: list[dict[str, Any]],
    ) -> tuple[str, int]:
        updated_context_doc = context_document
        enrichments_added = 0

        for entity in enriched_entities:
            spotify_data = entity.get("spotify", {})
            if spotify_data and spotify_data.get("url"):
                updated_context_doc = append_spotify_section(
                    updated_context_doc,
                    entity.get("name", "Unknown"),
                    spotify_data,
                )
                enrichments_added += 1

        if enrichments_added > 0:
            await self._update_context_document(poster_id, updated_context_doc)

        return updated_context_doc, enrichments_added

    async def _update_context_document(self, poster_id: str, context_document: str) -> None:
        query = """
            UPDATE vision_analysis
            SET context_document = $1,
                updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self._db_pool.acquire() as conn:
            await conn.execute(query, context_document, poster_id)

        logger.debug(
            "Context document updated for poster_id=%s (%s chars)",
            poster_id,
            len(context_document),
        )
