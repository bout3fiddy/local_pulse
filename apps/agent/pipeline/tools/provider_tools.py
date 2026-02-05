from __future__ import annotations

from typing import Any

from apps.agent.pipeline.enrich_entities import InMemoryEntityCache, build_provider_registry
from apps.pipeline.enrichment.services.entity_enrichment_runner import EntityEnrichmentRunner
from apps.pipeline.enrichment.services.entity_validator import EntityValidator
from apps.shared.constants import UNKNOWN_REGION


def _normalize_entities(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        return [payload]
    return []


async def enrich_entities_with_provider(
    *,
    provider: str,
    entities: Any,
    region: str | None = None,
    location_hint: str | None = None,
    user_urls: list[str] | None = None,
    search_context: str | None = None,
    run_id: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    normalized_entities = _normalize_entities(entities)
    if not normalized_entities:
        return {
            "provider": provider,
            "enriched_entities": [],
            "cache_hits": 0,
            "cache_misses": 0,
            "skipped": True,
            "reason": "no_entities",
        }

    entity_validator = EntityValidator()
    registry = build_provider_registry(entity_validator, allowed={provider})
    if not registry:
        return {
            "provider": provider,
            "enriched_entities": [],
            "cache_hits": 0,
            "cache_misses": 0,
            "skipped": True,
            "reason": "provider_not_configured",
        }

    runner = EntityEnrichmentRunner(
        entity_cache=InMemoryEntityCache(),
        entity_validator=entity_validator,
        provider_registry=registry,
    )

    enriched_entities, cache_hits, cache_misses = await runner.enrich_entities(
        normalized_entities,
        region=region or UNKNOWN_REGION,
        location_hint=location_hint,
        user_provided_urls=user_urls,
        poster_id=None,
        run_id=run_id,
        stage="agentic_prepare",
        force=force,
        search_context=search_context or "",
    )

    return {
        "provider": provider,
        "enriched_entities": enriched_entities,
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "skipped": False,
        "reason": None,
    }


__all__ = ["enrich_entities_with_provider"]
