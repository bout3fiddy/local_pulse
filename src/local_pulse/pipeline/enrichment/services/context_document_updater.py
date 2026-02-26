"""Context document persistence helpers for enrichment."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Literal

import asyncpg

from local_pulse.pipeline.enrichment.context.context_document import (
    append_soundcloud_section,
    append_spotify_section,
)
from local_pulse.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
from local_pulse.shared.entity_types import EntityType

logger = logging.getLogger(__name__)

HEADLINER_SECTION_PATTERN = re.compile(r"\n\n=== HEADLINER ===.*?(?=\n\n===|\Z)", re.DOTALL)
SPOTIFY_SECTION_PATTERN = re.compile(r"\n\n=== SPOTIFY: .*?(?=\n\n===|\Z)", re.DOTALL)
SOUNDCLOUD_SECTION_PATTERN = re.compile(r"\n\n=== SOUNDCLOUD: .*?(?=\n\n===|\Z)", re.DOTALL)


@dataclass(frozen=True)
class ProviderCandidateOperation:
    """Represents one matcher-approved provider payload to append."""

    provider: Literal["spotify", "soundcloud"]
    payload: dict[str, Any]


@dataclass(frozen=True)
class CandidateDecision:
    """Matcher decision for one entity candidate bundle."""

    allowed_indexes: tuple[int, ...] | None
    operations: tuple[ProviderCandidateOperation, ...]
    allowed_spotify_candidates: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class EntityEnrichmentPayload:
    """Normalized entity payload used by enrichment append stages."""

    entity: dict[str, Any]
    entity_name: str
    spotify_data: dict[str, Any]
    soundcloud_data: dict[str, Any]
    spotify_candidates: list[dict[str, Any]]
    soundcloud_candidates: list[dict[str, Any]]
    is_headliner: bool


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
        updated_context_doc = self._prune_existing_sections(context_document)
        enrichments_added = 0

        headliner = self._select_headliner_entity(enriched_entities)
        headliner_name = headliner.get("name") if headliner else None
        headliner_spotify_url: str | None = None

        for entity in enriched_entities:
            entity_payload = self._build_entity_payload(entity, headliner_name)
            decision = await self._resolve_candidate_decision(
                poster_id=poster_id,
                context_document=updated_context_doc,
                entity_payload=entity_payload,
            )

            if decision.allowed_indexes is not None:
                updated_context_doc, added = self._append_candidate_operations(
                    updated_context_doc,
                    entity_payload.entity_name,
                    decision.operations,
                )
                enrichments_added += added
                if entity_payload.is_headliner and headliner_spotify_url is None:
                    headliner_spotify_url = self._first_candidate_url(
                        decision.allowed_spotify_candidates
                    )
                continue

            updated_context_doc, added, direct_spotify_url = self._append_direct_sections(
                updated_context_doc,
                entity_payload,
            )
            enrichments_added += added
            if entity_payload.is_headliner and direct_spotify_url and headliner_spotify_url is None:
                headliner_spotify_url = direct_spotify_url

        if headliner_name and headliner_spotify_url:
            updated_context_doc = self._append_headliner_section(
                updated_context_doc,
                headliner_name,
                headliner_spotify_url,
            )

        if enrichments_added > 0:
            await self._update_context_document(poster_id, updated_context_doc)

        return updated_context_doc, enrichments_added

    def _prune_existing_sections(self, context_document: str) -> str:
        """Remove existing enrichment sections before appending new ones."""
        updated_context_doc = HEADLINER_SECTION_PATTERN.sub("", context_document)
        updated_context_doc = SPOTIFY_SECTION_PATTERN.sub("", updated_context_doc)
        return SOUNDCLOUD_SECTION_PATTERN.sub("", updated_context_doc).strip()

    def _build_entity_payload(
        self,
        entity: dict[str, Any],
        headliner_name: str | None,
    ) -> EntityEnrichmentPayload:
        """Normalize repeated entity dictionary lookups."""
        return EntityEnrichmentPayload(
            entity=entity,
            entity_name=str(entity.get("name", "Unknown")),
            spotify_data=entity.get("spotify", {}) or {},
            soundcloud_data=entity.get("soundcloud", {}) or {},
            spotify_candidates=entity.get("spotify_candidates", []) or [],
            soundcloud_candidates=entity.get("soundcloud_candidates", []) or [],
            is_headliner=self._names_match(entity.get("name"), headliner_name),
        )

    async def _resolve_candidate_decision(
        self,
        *,
        poster_id: str,
        context_document: str,
        entity_payload: EntityEnrichmentPayload,
    ) -> CandidateDecision:
        """Return matcher-gate decision for candidate-based append flow."""
        if (
            not entity_payload.spotify_candidates
            or not entity_payload.soundcloud_candidates
            or self._matcher_gate is None
        ):
            return CandidateDecision(
                allowed_indexes=None,
                operations=(),
                allowed_spotify_candidates=(),
            )

        try:
            candidate_bundle = [
                {"provider": "spotify", "payload": candidate}
                for candidate in entity_payload.spotify_candidates
            ] + [
                {"provider": "soundcloud", "payload": candidate}
                for candidate in entity_payload.soundcloud_candidates
            ]
            allowed_indexes = await self._matcher_gate.match_candidates(
                context_document=context_document,
                entity=entity_payload.entity,
                candidates=candidate_bundle,
                poster_id=poster_id,
            )
        except Exception as exc:
            logger.warning("Context matcher failed; skipping both: %s", exc)
            allowed_indexes = []

        return self._build_candidate_decision(
            allowed_indexes,
            entity_payload.spotify_candidates,
            entity_payload.soundcloud_candidates,
        )

    def _build_candidate_decision(
        self,
        allowed_indexes: list[int],
        spotify_candidates: list[dict[str, Any]],
        soundcloud_candidates: list[dict[str, Any]],
    ) -> CandidateDecision:
        """Translate matcher indexes into ordered provider append operations."""
        spotify_count = len(spotify_candidates)
        operations: list[ProviderCandidateOperation] = []
        allowed_spotify_candidates: list[dict[str, Any]] = []

        for idx in allowed_indexes:
            if idx < 0:
                continue
            if idx < spotify_count:
                candidate = spotify_candidates[idx]
                operations.append(ProviderCandidateOperation(provider="spotify", payload=candidate))
                allowed_spotify_candidates.append(candidate)
                continue

            sc_index = idx - spotify_count
            if 0 <= sc_index < len(soundcloud_candidates):
                operations.append(
                    ProviderCandidateOperation(
                        provider="soundcloud",
                        payload=soundcloud_candidates[sc_index],
                    )
                )

        return CandidateDecision(
            allowed_indexes=tuple(allowed_indexes),
            operations=tuple(operations),
            allowed_spotify_candidates=tuple(allowed_spotify_candidates),
        )

    def _append_candidate_operations(
        self,
        context_document: str,
        entity_name: str,
        operations: tuple[ProviderCandidateOperation, ...],
    ) -> tuple[str, int]:
        """Apply matcher-approved provider operations in order."""
        updated_context_doc = context_document
        enrichments_added = 0
        for operation in operations:
            updated_context_doc = self._append_provider_section(
                updated_context_doc,
                operation.provider,
                entity_name,
                operation.payload,
            )
            enrichments_added += 1
        return updated_context_doc, enrichments_added

    def _append_direct_sections(
        self,
        context_document: str,
        entity_payload: EntityEnrichmentPayload,
    ) -> tuple[str, int, str | None]:
        """Append direct provider payloads when matcher gate is not active."""
        updated_context_doc = context_document
        enrichments_added = 0
        spotify_url: str | None = None

        if self._has_provider_url(entity_payload.spotify_data):
            spotify_url = str(entity_payload.spotify_data.get("url"))
            updated_context_doc = self._append_provider_section(
                updated_context_doc,
                "spotify",
                entity_payload.entity_name,
                entity_payload.spotify_data,
            )
            enrichments_added += 1

        if self._has_provider_url(entity_payload.soundcloud_data):
            updated_context_doc = self._append_provider_section(
                updated_context_doc,
                "soundcloud",
                entity_payload.entity_name,
                entity_payload.soundcloud_data,
            )
            enrichments_added += 1

        return updated_context_doc, enrichments_added, spotify_url

    def _append_provider_section(
        self,
        context_document: str,
        provider: Literal["spotify", "soundcloud"],
        entity_name: str,
        payload: dict[str, Any],
    ) -> str:
        """Provider-specific section append operation."""
        if provider == "spotify":
            return append_spotify_section(context_document, entity_name, payload)
        return append_soundcloud_section(context_document, entity_name, payload)

    def _append_headliner_section(
        self,
        context_document: str,
        headliner_name: str,
        headliner_spotify_url: str,
    ) -> str:
        """Append synthesized headliner section."""
        return (
            f"{context_document}\n\n=== HEADLINER ===\n"
            f"Name: {headliner_name}\n"
            f"Spotify URL: {headliner_spotify_url}"
        )

    def _first_candidate_url(self, candidates: tuple[dict[str, Any], ...]) -> str | None:
        """Resolve the first valid URL from matcher-approved Spotify candidates."""
        for candidate in candidates:
            if candidate.get("url"):
                return str(candidate.get("url"))
        return None

    def _has_provider_url(self, provider_payload: dict[str, Any]) -> bool:
        """Whether provider payload includes a usable URL."""
        return bool(provider_payload and provider_payload.get("url"))

    def _names_match(self, left: Any, right: str | None) -> bool:
        """Case-insensitive normalized name comparison."""
        if left is None or right is None:
            return False
        return str(left).strip().lower() == str(right).strip().lower()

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
