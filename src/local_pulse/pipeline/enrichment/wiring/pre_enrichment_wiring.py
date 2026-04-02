"""
Pre-Enrichment composition root.

Builds a fully-wired ``PreEnrichmentProcessor`` with all its collaborators.
Keeps dependency assembly out of the stage class itself (SRP / DIP).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg

    from local_pulse.pipeline.enrichment.config import WorkerConfig
    from local_pulse.pipeline.enrichment.pre_enrichment import PreEnrichmentProcessor

logger = logging.getLogger(__name__)


def build_pre_enrichment_processor(
    db_pool: asyncpg.Pool,
    config: WorkerConfig,
) -> PreEnrichmentProcessor:
    """
    Factory that assembles *all* collaborators for ``PreEnrichmentProcessor``.

    The processor itself no longer creates concrete dependencies in its
    constructor; this wiring function does that work instead.

    @param db_pool: Database connection pool
    @param config: Worker configuration
    @return: Fully wired PreEnrichmentProcessor
    """
    # Late import to avoid circular dependency
    from local_pulse.pipeline.enrichment.pre_enrichment import PreEnrichmentProcessor
    from local_pulse.pipeline.enrichment.repositories import EventRepository, PosterRepository
    from local_pulse.pipeline.enrichment.services.content_moderator import ContentModerator
    from local_pulse.pipeline.enrichment.services.organizer_agent_processor import (
        OrganizerAgentProcessor,
    )
    from local_pulse.pipeline.enrichment.services.organizer_agent_storage import (
        OrganizerAgentStorage,
    )
    from local_pulse.pipeline.enrichment.services.venue_resolver import VenueResolver
    from local_pulse.shared.image_ingestor import ImageIngestor

    # --- repositories ---
    poster_repo = PosterRepository(db_pool)
    event_repo = EventRepository(db_pool)

    # --- organizer agent ---
    image_ingestor = ImageIngestor(
        api_key=config.openrouter_api_key,
        model=config.multimodal_model,
    )
    organizer_processor = OrganizerAgentProcessor(image_ingestor)

    # --- content moderation ---
    content_moderator = ContentModerator()

    # --- venue resolution (disabled by design; autocomplete-only) ---
    places_extractor = None
    if config.google_places_api_key:
        logger.info("Google Places key configured; venue resolution is disabled by design")
    else:
        logger.info("Google Places key not configured; venue resolution disabled")
    venue_resolver = VenueResolver(db_pool, places_extractor)

    # --- organizer agent storage ---
    organizer_storage = OrganizerAgentStorage(db_pool)

    return PreEnrichmentProcessor(
        db_pool,
        config,
        poster_repo=poster_repo,
        event_repo=event_repo,
        organizer_processor=organizer_processor,
        content_moderator=content_moderator,
        venue_resolver=venue_resolver,
        organizer_storage=organizer_storage,
    )
