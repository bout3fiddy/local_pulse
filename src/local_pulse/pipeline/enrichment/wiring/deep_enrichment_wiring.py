"""
Deep-Enrichment composition root.

Builds a fully-wired ``DeepEnrichmentProcessor`` with all its collaborators.
Keeps dependency assembly out of the stage class itself (SRP / DIP).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg

    from local_pulse.pipeline.enrichment.config import WorkerConfig
    from local_pulse.pipeline.enrichment.deep_enrichment import DeepEnrichmentProcessor

logger = logging.getLogger(__name__)


def build_deep_enrichment_processor(
    db_pool: asyncpg.Pool,
    config: WorkerConfig,
) -> DeepEnrichmentProcessor:
    """
    Factory that assembles *all* collaborators for ``DeepEnrichmentProcessor``.

    The processor itself no longer creates concrete dependencies in its
    constructor; this wiring function does that work instead.

    @param db_pool: Database connection pool
    @param config: Worker configuration
    @return: Fully wired DeepEnrichmentProcessor
    """
    from local_pulse.integrations.openrouter.client import OpenRouterClient

    # Late import to avoid circular dependency
    from local_pulse.pipeline.enrichment.deep_enrichment import DeepEnrichmentProcessor
    from local_pulse.pipeline.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor
    from local_pulse.pipeline.enrichment.extractors.spotify_extractor import SpotifyExtractor
    from local_pulse.pipeline.enrichment.protocols import EnrichmentProviderRegistry
    from local_pulse.pipeline.enrichment.repositories import EventRepository, PosterRepository
    from local_pulse.pipeline.enrichment.services.context_document_updater import (
        ContextDocumentUpdater,
    )
    from local_pulse.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
    from local_pulse.pipeline.enrichment.services.enriched_entity_store import EnrichedEntityStore
    from local_pulse.pipeline.enrichment.services.entity_cache import EntityCache
    from local_pulse.pipeline.enrichment.services.entity_enrichment_runner import (
        EntityEnrichmentRunner,
    )
    from local_pulse.pipeline.enrichment.services.entity_ranker import EntityRanker
    from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
    from local_pulse.pipeline.enrichment.services.non_music_providers import (
        EventPlatformEnrichmentProvider,
        InstagramEnrichmentProvider,
        WebsiteMetadataEnrichmentProvider,
        WikipediaEnrichmentProvider,
    )
    from local_pulse.pipeline.enrichment.services.soundcloud_provider import (
        SoundCloudEnrichmentProvider,
    )
    from local_pulse.pipeline.enrichment.services.spotify_provider import (
        SpotifyEnrichmentProvider,
    )

    # --- repositories ---
    poster_repo = PosterRepository(db_pool)
    event_repo = EventRepository(db_pool)

    # --- entity services ---
    entity_cache = EntityCache(db_pool, config.entity_cache_ttl_days)
    entity_validator = EntityValidator()
    entity_ranker = EntityRanker(entity_validator)

    # --- provider registry (OCP) ---
    registry = EnrichmentProviderRegistry()

    if config.spotify_client_id and config.spotify_client_secret:
        try:
            spotify_provider = SpotifyEnrichmentProvider(
                spotify_extractor=SpotifyExtractor(
                    client_id=config.spotify_client_id,
                    client_secret=config.spotify_client_secret,
                ),
                entity_validator=entity_validator,
            )
            registry.register(spotify_provider)
            logger.info("   Registered Spotify provider")
        except Exception as exc:
            logger.warning("   Spotify not available: %s", exc)

    if config.soundcloud_client_id and config.soundcloud_client_secret:
        try:
            soundcloud_provider = SoundCloudEnrichmentProvider(
                soundcloud_extractor=SoundCloudExtractor(
                    client_id=config.soundcloud_client_id,
                    client_secret=config.soundcloud_client_secret,
                    timeout=config.soundcloud_timeout_seconds,
                ),
                entity_validator=entity_validator,
            )
            registry.register(soundcloud_provider)
            logger.info("   Registered SoundCloud provider")
        except Exception as exc:
            logger.warning("   SoundCloud not available: %s", exc)

    # Non-music providers (lightweight, URL-based)
    for provider in [
        InstagramEnrichmentProvider(),
        EventPlatformEnrichmentProvider(),
        WebsiteMetadataEnrichmentProvider(),
        WikipediaEnrichmentProvider(),
    ]:
        registry.register(provider)

    # --- enrichment runner ---
    enrichment_runner = EntityEnrichmentRunner(
        entity_cache=entity_cache,
        entity_validator=entity_validator,
        provider_registry=registry,
    )

    # --- entity store ---
    entity_store = EnrichedEntityStore(db_pool)

    # --- context updater ---
    matcher_gate = None
    if config.openrouter_api_key and config.matcher_model:
        matcher_client = OpenRouterClient(
            api_key=config.openrouter_api_key,
            model=config.matcher_model,
        )
        matcher_gate = ContextMatcherGate(matcher_client)
    context_updater = ContextDocumentUpdater(db_pool, matcher_gate=matcher_gate)

    return DeepEnrichmentProcessor(
        db_pool,
        config,
        poster_repo=poster_repo,
        event_repo=event_repo,
        provider_registry=registry,
        entity_cache=entity_cache,
        entity_validator=entity_validator,
        entity_ranker=entity_ranker,
        enrichment_runner=enrichment_runner,
        entity_store=entity_store,
        context_updater=context_updater,
    )
