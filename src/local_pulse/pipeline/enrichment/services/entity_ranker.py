"""Entity ranking helpers for enrichment."""

import logging
from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.constants import (
    DEFAULT_ENRICHED_ENTITY_LIMIT,
    MAX_ENRICHED_ENTITY_LIMIT,
)
from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
from local_pulse.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EntityRankingResult:
    """Top entities plus candidate-count metadata for caller-side logging."""

    top_entities: list[dict[str, Any]]
    candidate_count: int


class EntityRanker:
    """Filter and rank entities for enrichment."""

    def __init__(self, entity_validator: EntityValidator) -> None:
        self._validator = entity_validator

    def get_top_entities(
        self,
        entities: list[dict[str, Any]],
        max_count: int | None = None,
        event_title: str = "",
        performers: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        return self.rank_entities(
            entities,
            max_count=max_count,
            event_title=event_title,
            performers=performers,
        ).top_entities

    def rank_entities(
        self,
        entities: list[dict[str, Any]],
        max_count: int | None = None,
        event_title: str = "",
        performers: list[str] | None = None,
    ) -> EntityRankingResult:
        if not entities:
            return EntityRankingResult(top_entities=[], candidate_count=0)

        non_venue_entities = self._filter_venues(entities)
        non_venue_entities = [
            e for e in non_venue_entities if e.get("entity_type", "").lower() != "event"
        ]

        filtered_entities = self._filter_title_matches(non_venue_entities, event_title)
        top_entities = self._select_with_priority(
            filtered_entities,
            max_count=max_count,
            performers=performers,
        )
        self._log_ranking(top_entities)

        return EntityRankingResult(
            top_entities=top_entities,
            candidate_count=len(filtered_entities),
        )

    def _filter_venues(self, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
        non_venue = [
            e for e in entities if not EntityType.normalize(e.get("entity_type", "")).is_venue
        ]
        logger.info("Filtered %s non-venue entities from %s total", len(non_venue), len(entities))
        return non_venue

    def _filter_title_matches(
        self, entities: list[dict[str, Any]], event_title: str
    ) -> list[dict[str, Any]]:
        if not event_title:
            return entities

        filtered = [
            e
            for e in entities
            if EntityType.normalize(e.get("entity_type", "")).is_musical
            or not self._validator.is_title_match(e.get("name", ""), event_title)
        ]
        if len(filtered) < len(entities):
            logger.info(
                "Filtered out %s non-musical entities matching event title",
                len(entities) - len(filtered),
            )
        return filtered

    def _sort_and_limit(
        self, entities: list[dict[str, Any]], max_count: int
    ) -> list[dict[str, Any]]:
        sorted_entities = sorted(
            entities, key=lambda e: e.get("importance_score", 0.5), reverse=True
        )
        return sorted_entities[:max_count]

    @staticmethod
    def _selection_key(entity: dict[str, Any]) -> str:
        return str(entity.get("name", "")).strip().lower()

    def _append_if_unique(
        self,
        entity: dict[str, Any],
        *,
        selected: list[dict[str, Any]],
        seen: set[str],
    ) -> None:
        key = self._selection_key(entity)
        if not key or key in seen:
            return
        seen.add(key)
        selected.append(entity)

    def _select_with_priority(
        self,
        entities: list[dict[str, Any]],
        *,
        max_count: int | None,
        performers: list[str] | None,
    ) -> list[dict[str, Any]]:
        limit = max_count or DEFAULT_ENRICHED_ENTITY_LIMIT
        performer_set = {p.strip().lower() for p in performers or [] if isinstance(p, str)}

        headliner = self._select_headliner_entity(entities)
        priority: list[dict[str, Any]] = []

        for entity in entities:
            name = self._selection_key(entity)
            if not name:
                continue
            if performer_set and name in performer_set:
                priority.append(entity)

        if headliner and headliner not in priority:
            priority.append(headliner)

        target_limit = max(limit, len(priority))
        target_limit = min(target_limit, MAX_ENRICHED_ENTITY_LIMIT)

        sorted_entities = self._sort_and_limit(entities, MAX_ENRICHED_ENTITY_LIMIT)

        selected: list[dict[str, Any]] = []
        seen: set[str] = set()

        for entity in priority:
            self._append_if_unique(entity, selected=selected, seen=seen)

        for entity in sorted_entities:
            if len(selected) >= target_limit:
                break
            self._append_if_unique(entity, selected=selected, seen=seen)

        return selected

    def _select_headliner_entity(self, entities: list[dict[str, Any]]) -> dict[str, Any] | None:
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

    def _log_ranking(self, top_entities: list[dict[str, Any]]) -> None:
        if not top_entities:
            return

        logger.info("Top %s entities by importance_score:", len(top_entities))
        for i, entity in enumerate(top_entities, 1):
            score = entity.get("importance_score", 0.5)
            logger.info(
                "  %s. %s (%s) - score: %.2f",
                i,
                entity.get("name"),
                entity.get("entity_type"),
                score,
            )
