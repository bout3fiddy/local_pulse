from __future__ import annotations

from typing import Any

from apps.pipeline.enrichment.services.entity_ranker import EntityRanker
from apps.pipeline.enrichment.services.entity_validator import EntityValidator


def rank_entities(
    entities: list[dict[str, Any]] | None,
    *,
    max_count: int | None = None,
    event_title: str = "",
    performers: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not entities:
        return []

    normalized = [entity for entity in entities if isinstance(entity, dict)]
    if not normalized:
        return []

    ranker = EntityRanker(EntityValidator())
    return ranker.get_top_entities(
        normalized,
        max_count=max_count,
        event_title=event_title or "",
        performers=performers,
    )


__all__ = ["rank_entities"]
