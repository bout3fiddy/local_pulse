"""Context document persistence helpers for enrichment."""

from __future__ import annotations

import logging
import re
from typing import Any

import asyncpg

from apps.enrichment.context.context_document import append_spotify_section
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)

HEADLINER_SECTION_PATTERN = re.compile(r"\n\n=== HEADLINER ===.*?(?=\n\n===|\Z)", re.DOTALL)
SPOTIFY_SECTION_PATTERN = re.compile(r"\n\n=== SPOTIFY: .*?(?=\n\n===|\Z)", re.DOTALL)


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
        updated_context_doc = HEADLINER_SECTION_PATTERN.sub("", context_document)
        updated_context_doc = SPOTIFY_SECTION_PATTERN.sub("", updated_context_doc).strip()
        enrichments_added = 0

        headliner = self._select_headliner_entity(enriched_entities)
        headliner_name = headliner.get("name") if headliner else None
        headliner_spotify_url = None

        for entity in enriched_entities:
            spotify_data = entity.get("spotify", {})
            if spotify_data and spotify_data.get("url"):
                if (
                    headliner_name
                    and entity.get("name")
                    and str(entity.get("name")).strip().lower()
                    == str(headliner_name).strip().lower()
                ):
                    headliner_spotify_url = spotify_data.get("url")
                updated_context_doc = append_spotify_section(
                    updated_context_doc,
                    entity.get("name", "Unknown"),
                    spotify_data,
                )
                enrichments_added += 1

        if headliner_name and headliner_spotify_url:
            headliner_section = (
                f"\n\n=== HEADLINER ===\n"
                f"Name: {headliner_name}\n"
                f"Spotify URL: {headliner_spotify_url}"
            )
            updated_context_doc += headliner_section

        if enrichments_added > 0:
            await self._update_context_document(poster_id, updated_context_doc)

        return updated_context_doc, enrichments_added

    def _select_headliner_entity(self, entities: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Select headliner entity based on importance_score among musical performers."""
        musical_entities = [
            entity
            for entity in entities
            if EntityType.normalize(str(entity.get("entity_type", ""))).is_musical
        ]
        if not musical_entities:
            return None

        return max(
            musical_entities,
            key=lambda e: float(e.get("importance_score", 0.0) or 0.0),
        )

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
