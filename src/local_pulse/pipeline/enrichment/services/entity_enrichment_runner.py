"""Entity enrichment runner with caching and provider orchestration."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.extractors.spotify_errors import SpotifyResponseError
from local_pulse.pipeline.enrichment.protocols import EnrichmentProviderRegistry
from local_pulse.pipeline.enrichment.services.entity_cache import EntityCache
from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
from local_pulse.shared.constants import ENTITY_ENRICHMENT_CONCURRENCY_LIMIT

logger = logging.getLogger(__name__)

DEFAULT_IMPORTANCE_SCORE = 0.5
DEFAULT_CONFIDENCE = 0.9
DESCRIPTION_PROVIDER_PRIORITY = (
    "wikipedia",
    "spotify",
    "website_metadata",
    "event_platform",
    "instagram",
    "bandcamp",
    "soundcloud",
)


@dataclass(frozen=True)
class EnrichmentContext:
    """Shared request context for entity enrichment providers."""

    region: str
    location_hint: str | None = None
    user_provided_urls: list[str] | None = None
    poster_id: str | None = None
    run_id: str | None = None
    stage: str | None = None
    force: bool = False
    search_context: str = ""


ProviderResultHandler = Callable[[dict[str, Any], dict[str, Any]], None]


class EntityEnrichmentRunner:
    """Run enrichment providers with cache tracking."""

    def __init__(
        self,
        *,
        entity_cache: EntityCache,
        entity_validator: EntityValidator,
        provider_registry: EnrichmentProviderRegistry,
    ) -> None:
        self._entity_cache = entity_cache
        self._entity_validator = entity_validator
        self._provider_registry = provider_registry
        self._provider_result_handlers: dict[str, ProviderResultHandler] = {
            "spotify": self._handle_spotify_result,
            "soundcloud": self._handle_soundcloud_result,
            "bandcamp": self._handle_bandcamp_result,
            "instagram": self._handle_instagram_result,
            "event_platform": self._handle_event_platform_result,
            "website_metadata": self._handle_website_metadata_result,
            "wikipedia": self._handle_wikipedia_result,
        }

    async def enrich_entities(
        self,
        entities: list[dict[str, Any]],
        *,
        context: EnrichmentContext,
    ) -> tuple[list[dict[str, Any]], int, int]:
        enriched_entities: list[dict[str, Any]] = []
        cache_hits = 0
        cache_misses = 0

        semaphore = asyncio.Semaphore(ENTITY_ENRICHMENT_CONCURRENCY_LIMIT)

        async def _process_entity(
            index: int, entity: dict[str, Any]
        ) -> tuple[int, dict[str, Any] | None, int, int]:
            entity_name = entity["name"]
            entity_type = entity["entity_type"]
            importance_score = entity.get("importance_score", DEFAULT_IMPORTANCE_SCORE)

            logger.info(
                "Processing: %s (%s, importance=%.2f)",
                entity_name,
                entity_type,
                float(importance_score),
            )

            async with semaphore:
                enriched_data = await self._enrich_with_cache(entity, context)

            if enriched_data.get("from_cache"):
                logger.info("Cache HIT")
                cache_hit = 1
                cache_miss = 0
            else:
                logger.info("Cache MISS - enriched")
                cache_hit = 0
                cache_miss = 1

            if not self._entity_validator.has_useful_content(enriched_data):
                logger.info("Filtered out low-quality enrichment")
                return index, None, cache_hit, cache_miss

            payload = self._build_enriched_entity_payload(
                entity,
                enriched_data,
                default_importance=importance_score,
            )
            return index, payload, cache_hit, cache_miss

        tasks = [
            asyncio.create_task(_process_entity(index, entity))
            for index, entity in enumerate(entities)
        ]
        if tasks:
            results = await asyncio.gather(*tasks)
            for _, payload, cache_hit, cache_miss in sorted(results, key=lambda item: item[0]):
                cache_hits += cache_hit
                cache_misses += cache_miss
                if payload:
                    enriched_entities.append(payload)

        return enriched_entities, cache_hits, cache_misses

    def _build_enriched_entity_payload(
        self,
        entity: dict[str, Any],
        enriched_data: dict[str, Any],
        *,
        default_importance: float,
    ) -> dict[str, Any]:
        spotify_data = enriched_data.get("spotify", {})
        soundcloud_data = enriched_data.get("soundcloud", {})

        spotify_candidates: list[dict[str, Any]] = []
        if isinstance(spotify_data, dict):
            spotify_candidates = spotify_data.pop("candidates", []) or []

        soundcloud_candidates: list[dict[str, Any]] = []
        if isinstance(soundcloud_data, dict):
            soundcloud_candidates = soundcloud_data.pop("candidates", []) or []

        return {
            "name": entity["name"],
            "entity_type": entity["entity_type"],
            "importance_score": default_importance,
            "confidence": entity.get("confidence", DEFAULT_CONFIDENCE),
            "description": enriched_data.get("description", ""),
            "spotify": spotify_data,
            "soundcloud": soundcloud_data,
            "spotify_candidates": spotify_candidates,
            "soundcloud_candidates": soundcloud_candidates,
            "social_media": enriched_data.get("social_media", {}),
            "google_places": enriched_data.get("google_places", {}),
            "known_urls": enriched_data.get("known_urls", {}),
            "search_query": entity.get("search_query", entity["name"]),
            "from_cache": enriched_data["from_cache"],
        }

    async def _enrich_with_cache(
        self,
        entity: dict[str, Any],
        context: EnrichmentContext,
    ) -> dict[str, Any]:
        normalized_name = entity["name"].lower().strip()
        entity_type = entity["entity_type"]

        if not context.force:
            cached_data = await self._get_cached_enrichment(
                normalized_name,
                entity_type,
                context.region,
            )
            if cached_data is not None:
                return cached_data

        if context.force:
            logger.info("Force mode - bypassing cache for: %s", entity["name"])

        enriched_data = await self._run_enrichment_providers(
            entity,
            context=context,
        )
        enriched_data["from_cache"] = False

        await self._entity_cache.store(normalized_name, entity_type, context.region, enriched_data)

        return enriched_data

    async def _get_cached_enrichment(
        self,
        normalized_name: str,
        entity_type: str,
        region: str,
    ) -> dict[str, Any] | None:
        cached = await self._entity_cache.get(normalized_name, entity_type, region)
        if cached and self._entity_cache.is_fresh(cached.last_enriched_at):
            await self._entity_cache.increment_hit_count(cached.id)
            enriched_data = self._entity_cache.parse_cached_data(cached).copy()
            enriched_data["from_cache"] = True
            return enriched_data
        return None

    async def _run_enrichment_providers(
        self,
        entity: dict[str, Any],
        *,
        context: EnrichmentContext,
    ) -> dict[str, Any]:
        entity_type = entity.get("entity_type", "")
        enriched, description_candidates = self._initialize_enriched_state(entity)

        providers = self._provider_registry.get_providers_for(entity_type)

        entity_payload = self._build_provider_payload(entity, context=context)

        tasks = [
            provider.enrich(
                entity_payload,
                poster_id=context.poster_id,
                run_id=context.run_id,
                stage=context.stage,
            )
            for provider in providers
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for provider, result in zip(providers, results, strict=False):
            if isinstance(result, SpotifyResponseError):
                logger.error(
                    "Provider %s response schema invalid: %s",
                    provider.provider_name,
                    result,
                )
                continue
            if isinstance(result, Exception):
                logger.warning("Provider %s failed: %s", provider.provider_name, result)
                continue

            if result is None:
                continue

            self._apply_provider_result(enriched, description_candidates, result)

        enriched["description"] = self._select_description(description_candidates)

        return enriched

    def _initialize_enriched_state(
        self, entity: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        enriched: dict[str, Any] = {
            "description": "",
            "spotify": {},
            "soundcloud": {},
            "social_media": {},
            "google_places": {},
            "known_urls": {},
        }
        description_candidates: dict[str, str] = {}

        known_urls = entity.get("known_urls", {})
        if isinstance(known_urls, dict):
            enriched["known_urls"] = known_urls
            for platform, url in known_urls.items():
                if not url:
                    continue
                enriched["social_media"][platform] = url

        return enriched, description_candidates

    def _build_provider_payload(
        self,
        entity: dict[str, Any],
        *,
        context: EnrichmentContext,
    ) -> dict[str, Any]:
        payload = dict(entity)
        if context.location_hint:
            payload["location_hint"] = context.location_hint
        if context.user_provided_urls:
            payload["user_provided_urls"] = context.user_provided_urls
        if context.search_context:
            payload["search_context"] = context.search_context
        payload["region"] = context.region
        return payload

    def _apply_provider_result(
        self,
        enriched: dict[str, Any],
        description_candidates: dict[str, str],
        result: Any,
    ) -> None:
        provider_data = result.provider_data
        if isinstance(provider_data, dict):
            handler = self._provider_result_handlers.get(result.provider_name)
            if handler:
                handler(enriched, provider_data)

        if result.description:
            description_candidates[result.provider_name] = result.description

    def _handle_spotify_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        enriched["spotify"] = provider_data

    def _handle_soundcloud_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        enriched["soundcloud"] = provider_data
        self._set_social_media_url(enriched, platform="soundcloud", provider_data=provider_data)

    def _handle_bandcamp_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        enriched["social_media"]["bandcamp"] = provider_data

    def _handle_instagram_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        self._set_social_media_url(enriched, platform="instagram", provider_data=provider_data)

    def _handle_event_platform_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        platform = str(provider_data.get("platform") or "event_platform")
        self._set_social_media_url(enriched, platform=platform, provider_data=provider_data)

    def _handle_website_metadata_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        url = self._set_social_media_url(
            enriched,
            platform="website",
            provider_data=provider_data,
        )
        if url:
            enriched["known_urls"]["website"] = url

    def _handle_wikipedia_result(
        self, enriched: dict[str, Any], provider_data: dict[str, Any]
    ) -> None:
        self._set_social_media_url(enriched, platform="wikipedia", provider_data=provider_data)

    def _set_social_media_url(
        self,
        enriched: dict[str, Any],
        *,
        platform: str,
        provider_data: dict[str, Any],
        url_key: str = "url",
    ) -> str | None:
        url = provider_data.get(url_key)
        if isinstance(url, str) and url:
            enriched["social_media"][platform] = url
            return url
        return None

    def _select_description(self, description_candidates: dict[str, str]) -> str:
        if not description_candidates:
            return ""
        for provider_name in DESCRIPTION_PROVIDER_PRIORITY:
            if provider_name in description_candidates:
                return description_candidates[provider_name]
        return next(iter(description_candidates.values()))
