from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from apps.pipeline.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor
from apps.pipeline.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.pipeline.enrichment.protocols import EnrichmentProviderRegistry
from apps.pipeline.enrichment.services.entity_cache import EntityCache
from apps.pipeline.enrichment.services.entity_enrichment_runner import EntityEnrichmentRunner
from apps.pipeline.enrichment.services.entity_ranker import EntityRanker
from apps.pipeline.enrichment.services.entity_validator import EntityValidator
from apps.pipeline.enrichment.services.non_music_providers import (
    EventPlatformEnrichmentProvider,
    InstagramEnrichmentProvider,
    WebsiteMetadataEnrichmentProvider,
    WikipediaEnrichmentProvider,
)
from apps.pipeline.enrichment.services.soundcloud_provider import SoundCloudEnrichmentProvider
from apps.pipeline.enrichment.services.spotify_provider import SpotifyEnrichmentProvider
from apps.shared.constants import ENTITY_CACHE_TTL_DAYS
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

SECONDS_PER_DAY = 86400.0


@dataclass
class MemoryCachedEntity:
    id: str
    data: dict[str, Any]
    last_enriched_at: datetime
    hit_count: int = 0


class InMemoryEntityCache:
    """In-memory cache to avoid DB dependencies during agentic prepare."""

    def __init__(self, ttl_days: int = ENTITY_CACHE_TTL_DAYS) -> None:
        self._ttl_days = ttl_days
        self._cache: dict[str, MemoryCachedEntity] = {}

    def _key(self, normalized_name: str, entity_type: str, region: str) -> str:
        return f"{region}:{entity_type}:{normalized_name}"

    async def get(
        self,
        normalized_name: str,
        entity_type: str,
        region: str,
        *,
        version: str | None = None,
    ) -> MemoryCachedEntity | None:
        _ = version
        key = self._key(normalized_name, entity_type, region)
        cached = self._cache.get(key)
        if not cached:
            return None
        if not self.is_fresh(cached.last_enriched_at):
            return None
        return cached

    async def store(
        self,
        normalized_name: str,
        entity_type: str,
        region: str,
        data: dict[str, Any],
        version: str | None = None,
    ) -> None:
        _ = version
        key = self._key(normalized_name, entity_type, region)
        self._cache[key] = MemoryCachedEntity(
            id=key,
            data=data,
            last_enriched_at=datetime.now(timezone.utc),
            hit_count=0,
        )

    async def increment_hit_count(self, cache_id: str) -> None:
        cached = self._cache.get(cache_id)
        if cached:
            cached.hit_count += 1

    def is_fresh(self, last_enriched_at: datetime) -> bool:
        if self._ttl_days <= 0:
            return False
        age = datetime.now(last_enriched_at.tzinfo) - last_enriched_at
        return (age.total_seconds() / SECONDS_PER_DAY) < self._ttl_days

    def parse_cached_data(self, cached: MemoryCachedEntity) -> dict[str, Any]:
        return cached.data if isinstance(cached.data, dict) else {}


def _normalize_entities(entities: Any) -> list[dict[str, Any]]:
    if not isinstance(entities, list):
        return []
    return [e for e in entities if isinstance(e, dict)]


def _extract_event_context(
    vision: dict[str, Any],
) -> tuple[str, str | None, str, list[Any]]:
    vision_context = vision.get("vision_context", {})
    search_context = (
        vision_context.get("search_context", "") if isinstance(vision_context, dict) else ""
    )

    events_raw = vision.get("events", [])
    events = events_raw if isinstance(events_raw, list) else []
    event_location = events[0].get("location") if events else None
    event_title = events[0].get("title", "") if events else ""
    performers = events[0].get("performers", []) if events else []
    performers_list = performers if isinstance(performers, list) else []

    return search_context, event_location, event_title, performers_list


def build_provider_registry(
    entity_validator: EntityValidator, allowed: set[str] | None = None
) -> EnrichmentProviderRegistry:
    registry = EnrichmentProviderRegistry()

    if allowed is None:
        allowed_lower: set[str] | None = {
            "instagram",
            "event_platform",
            "website_metadata",
            "wikipedia",
        }
    else:
        allowed_lower = {p.lower() for p in allowed}

    if (
        (allowed_lower and "spotify" in allowed_lower)
        and settings.spotify_client_id
        and settings.spotify_client_secret
    ):
        extractor = SpotifyExtractor(
            client_id=settings.spotify_client_id,
            client_secret=settings.spotify_client_secret,
        )
        registry.register(
            SpotifyEnrichmentProvider(
                spotify_extractor=extractor,
                entity_validator=entity_validator,
            )
        )

    if (
        (allowed_lower and "soundcloud" in allowed_lower)
        and settings.soundcloud_client_id
        and settings.soundcloud_client_secret
    ):
        extractor = SoundCloudExtractor(
            client_id=settings.soundcloud_client_id,
            client_secret=settings.soundcloud_client_secret,
            timeout=settings.soundcloud_timeout_seconds,
        )
        registry.register(
            SoundCloudEnrichmentProvider(
                soundcloud_extractor=extractor,
                entity_validator=entity_validator,
            )
        )

    if allowed_lower is None or "instagram" in allowed_lower:
        registry.register(InstagramEnrichmentProvider())

    if allowed_lower is None or "event_platform" in allowed_lower:
        registry.register(EventPlatformEnrichmentProvider())

    if allowed_lower is None or "website_metadata" in allowed_lower:
        registry.register(WebsiteMetadataEnrichmentProvider())

    if allowed_lower is None or "wikipedia" in allowed_lower:
        registry.register(WikipediaEnrichmentProvider())

    return registry


async def enrich_entities_from_vision(
    vision: dict[str, Any],
    *,
    user_provided_urls: Iterable[str] | None = None,
    region: str | None = None,
    location_hint: str | None = None,
    max_entities: int | None = None,
    providers: set[str] | None = None,
    run_id: str | None = None,
    use_db_cache: bool = False,
    database_url: str | None = None,
) -> list[dict[str, Any]]:
    entities = _normalize_entities(vision.get("entities", []))
    if not entities:
        return []

    search_context, event_location, event_title, performers = _extract_event_context(vision)
    resolved_location = location_hint or event_location
    resolved_region = region or "unknown"

    entity_validator = EntityValidator()
    registry = build_provider_registry(entity_validator, providers)
    if not registry:
        logger.info("No enrichment providers configured - skipping entity enrichment")
        return []

    ranker = EntityRanker(entity_validator)
    top_entities = ranker.get_top_entities(
        entities,
        max_count=max_entities,
        event_title=event_title,
        performers=performers,
    )

    if not top_entities:
        return []

    cache = InMemoryEntityCache()
    pool = None
    try:
        if use_db_cache:
            from apps.agentic_gateway.storage.db import get_pool

            pool = await get_pool(database_url=database_url)
            cache = EntityCache(pool, settings.entity_cache_ttl_days)

        runner = EntityEnrichmentRunner(
            entity_cache=cache,
            entity_validator=entity_validator,
            provider_registry=registry,
        )

        enriched_entities, _, _ = await runner.enrich_entities(
            top_entities,
            region=resolved_region,
            location_hint=resolved_location,
            user_provided_urls=list(user_provided_urls) if user_provided_urls else None,
            poster_id=None,
            run_id=run_id,
            stage="agentic_prepare",
            search_context=search_context,
        )
        return enriched_entities
    finally:
        if pool is not None:
            await pool.close()
