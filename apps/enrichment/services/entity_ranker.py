"""Entity ranking helpers for enrichment."""

from __future__ import annotations

import logging
from typing import Any

from apps.enrichment.services.entity_validator import EntityValidator
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


class EntityRanker:
    """Filter and rank entities for enrichment."""

    def __init__(self, entity_validator: EntityValidator) -> None:
        self._validator = entity_validator

    def get_top_entities(
        self,
        entities: list[dict[str, Any]],
        max_count: int = 5,
        event_title: str = "",
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if not entities:
            return [], []

        non_venue_entities = self._filter_venues(entities)
        event_type_entities = self._extract_event_entities(non_venue_entities)
        non_venue_entities = [
            e for e in non_venue_entities if e.get("entity_type", "").lower() != "event"
        ]

        non_venue_entities = self._filter_title_matches(non_venue_entities, event_title)
        top_entities = self._sort_and_limit(non_venue_entities, max_count)
        self._log_ranking(top_entities)

        return top_entities, event_type_entities

    def _filter_venues(self, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
        non_venue = [
            e for e in entities if not EntityType.normalize(e.get("entity_type", "")).is_venue
        ]
        logger.info("Filtered %s non-venue entities from %s total", len(non_venue), len(entities))
        return non_venue

    def _extract_event_entities(self, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
        event_entities = [e for e in entities if e.get("entity_type", "").lower() == "event"]
        if event_entities:
            logger.info(
                "Found %s event-type entities to merge into event description",
                len(event_entities),
            )
        return event_entities

    def _filter_title_matches(
        self, entities: list[dict[str, Any]], event_title: str
    ) -> list[dict[str, Any]]:
        if not event_title:
            return entities

        filtered = [
            e
            for e in entities
            if not self._validator.is_title_match(e.get("name", ""), event_title)
        ]
        if len(filtered) < len(entities):
            logger.info(
                "Filtered out %s entities matching event title", len(entities) - len(filtered)
            )
        return filtered

    def _sort_and_limit(
        self, entities: list[dict[str, Any]], max_count: int
    ) -> list[dict[str, Any]]:
        sorted_entities = sorted(
            entities, key=lambda e: e.get("importance_score", 0.5), reverse=True
        )
        return sorted_entities[:max_count]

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
