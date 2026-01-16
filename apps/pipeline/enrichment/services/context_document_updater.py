"""Context document persistence helpers for enrichment."""

from __future__ import annotations

import logging
import re
from typing import Any

import asyncpg

from apps.pipeline.enrichment.context.context_document import (
    append_soundcloud_section,
    append_spotify_section,
)
from apps.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)

HEADLINER_SECTION_PATTERN = re.compile(r"\n\n=== HEADLINER ===.*?(?=\n\n===|\Z)", re.DOTALL)
SPOTIFY_SECTION_PATTERN = re.compile(r"\n\n=== SPOTIFY: .*?(?=\n\n===|\Z)", re.DOTALL)
SOUNDCLOUD_SECTION_PATTERN = re.compile(r"\n\n=== SOUNDCLOUD: .*?(?=\n\n===|\Z)", re.DOTALL)


class ContextDocumentUpdater:
    """Append enrichment sections and persist context documents."""

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        matcher_gate: ContextMatcherGate | None = None,
    ) -> None:
        self._db_pool = db_pool
        self._matcher_gate = matcher_gate

    async def append_spotify_sections(
        self,
        *,
        poster_id: str,
        context_document: str,
        enriched_entities: list[dict[str, Any]],
    ) -> tuple[str, int]:
        updated_context_doc = HEADLINER_SECTION_PATTERN.sub("", context_document)
        updated_context_doc = SPOTIFY_SECTION_PATTERN.sub("", updated_context_doc)
        updated_context_doc = SOUNDCLOUD_SECTION_PATTERN.sub("", updated_context_doc).strip()
        enrichments_added = 0

        headliner = self._select_headliner_entity(enriched_entities)
        headliner_name = headliner.get("name") if headliner else None
        headliner_spotify_url = None

        for entity in enriched_entities:
            entity_name = entity.get("name", "Unknown")
            spotify_data = entity.get("spotify", {})
            soundcloud_data = entity.get("soundcloud", {})
            spotify_candidates = entity.get("spotify_candidates", []) or []
            soundcloud_candidates = entity.get("soundcloud_candidates", []) or []

            spotify_available = bool(spotify_data and spotify_data.get("url"))
            soundcloud_available = bool(soundcloud_data and soundcloud_data.get("url"))

            allowed_indexes: list[int] | None = None
            if spotify_candidates and soundcloud_candidates and self._matcher_gate is not None:
                try:
                    candidate_bundle = [
                        {"provider": "spotify", "payload": c} for c in spotify_candidates
                    ] + [{"provider": "soundcloud", "payload": c} for c in soundcloud_candidates]
                    allowed_indexes = await self._matcher_gate.match_candidates(
                        context_document=updated_context_doc,
                        entity=entity,
                        candidates=candidate_bundle,
                        poster_id=poster_id,
                    )
                except Exception as exc:
                    logger.warning("Context matcher failed; skipping both: %s", exc)
                    allowed_indexes = []

            if spotify_candidates and allowed_indexes is not None:
                allowed_spotify_candidates: list[dict[str, Any]] = []
                for idx in allowed_indexes:
                    if idx < 0:
                        continue
                    if idx < len(spotify_candidates):
                        candidate = spotify_candidates[idx]
                        allowed_spotify_candidates.append(candidate)
                        updated_context_doc = append_spotify_section(
                            updated_context_doc,
                            entity_name,
                            candidate,
                        )
                        enrichments_added += 1
                    else:
                        sc_index = idx - len(spotify_candidates)
                        if 0 <= sc_index < len(soundcloud_candidates):
                            candidate = soundcloud_candidates[sc_index]
                            updated_context_doc = append_soundcloud_section(
                                updated_context_doc,
                                entity_name,
                                candidate,
                            )
                            enrichments_added += 1

                if (
                    headliner_name
                    and entity.get("name")
                    and str(entity.get("name")).strip().lower()
                    == str(headliner_name).strip().lower()
                ):
                    for candidate in allowed_spotify_candidates:
                        if candidate.get("url"):
                            headliner_spotify_url = candidate.get("url")
                            break
            elif spotify_available and (allowed_indexes is None):
                if (
                    headliner_name
                    and entity.get("name")
                    and str(entity.get("name")).strip().lower()
                    == str(headliner_name).strip().lower()
                ):
                    headliner_spotify_url = spotify_data.get("url")
                updated_context_doc = append_spotify_section(
                    updated_context_doc,
                    entity_name,
                    spotify_data,
                )
                enrichments_added += 1

            if soundcloud_available and (allowed_indexes is None):
                updated_context_doc = append_soundcloud_section(
                    updated_context_doc,
                    entity_name,
                    soundcloud_data,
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
