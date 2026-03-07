"""
Deep Enrichment Processor - Stage 3 of the 3-Stage Pipeline (Entity Enrichment)

Purpose:
    Enriches the Top 5 entities (ranked by vision's importance_score) with:
    - Entity cache lookup (enrich once, never more)
    - Extensible provider-based enrichment (Spotify, future providers)
    - Quality filtering (LLM-as-judge approach)

    This stage adds Spotify embeds and artist metadata to entities.
    The enrichment data is APPENDED to the context_document for the
    LLM compiler (Stage 4) to use.

Architecture:
    1. Load vision data (entities with importance_score)
    2. Filter out venues (handled by Google Places in Stage 2)
    3. Sort by importance_score, take top 5
    4. For each entity: check cache → enrich via providers if miss → store to cache
    5. Append enrichment data to context_document
    6. Store enriched entities to database

Design Decisions:
    - Aggressive caching (30-day freshness, hit tracking)
    - Top 5 only (vision already ranked by importance)
    - Context document is updated with enrichment sections for compiler
    - No external web search (removed Exa - cost savings, signal-to-noise)
    - Extends BaseEnrichmentProcessor for DRY compliance
    - DIP: Accepts EnrichmentProviderRegistry via constructor for testability
    - OCP: New providers can be added without modifying this file
"""

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import asyncpg

from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.core.base_processor import BaseEnrichmentProcessor
from local_pulse.pipeline.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor
from local_pulse.pipeline.enrichment.extractors.spotify_extractor import SpotifyExtractor
from local_pulse.pipeline.enrichment.provider_registry import EnrichmentProviderRegistry
from local_pulse.pipeline.enrichment.services.context_document_updater import ContextDocumentUpdater
from local_pulse.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
from local_pulse.pipeline.enrichment.services.enriched_entity_store import EnrichedEntityStore
from local_pulse.pipeline.enrichment.services.entity_cache import EntityCache
from local_pulse.pipeline.enrichment.services.entity_enrichment_runner import (
    EnrichmentContext,
    EntityEnrichmentRunner,
)
from local_pulse.pipeline.enrichment.services.entity_ranker import EntityRanker, EntityRankingResult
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
    SpotifyEnrichmentProvider,  # Used in _create_default_registry
)
from local_pulse.shared.constants import UNKNOWN_REGION
from local_pulse.shared.entity_limits import MIN_CITY_NAME_LENGTH
from local_pulse.shared.entity_types import PosterResultBase

if TYPE_CHECKING:
    from local_pulse.pipeline.enrichment.core.base_processor import (
        EventRepositoryProtocol,
        PosterRepositoryProtocol,
    )

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderFactorySpec:
    """Provider registration factory metadata."""

    provider_name: str
    factory: Callable[[], Any]


@dataclass
class DeepEnrichmentResult(PosterResultBase):
    """
    Result container for Stage 3 deep enrichment processing.

    @param success: Whether processing succeeded
    @param poster_id: UUID of processed poster
    @param entities_enriched: Number of entities successfully enriched
    @param cache_hits: Number of cache hits
    @param cache_misses: Number of cache misses
    @param processing_time: Total processing time in seconds
    @param error: Error message if failed
    """

    entities_enriched: int = 0
    cache_hits: int = 0
    cache_misses: int = 0


class DeepEnrichmentProcessor(BaseEnrichmentProcessor["DeepEnrichmentResult"]):
    """
    Stage 3 Deep Enrichment Processor.

    Enriches Top 5 entities with caching and quality filtering.
    Extends BaseEnrichmentProcessor for common initialization and process flow.

    Design Principles:
        - DIP: Accepts EnrichmentProviderRegistry via constructor for testability
        - OCP: New providers can be added to registry without modifying this class
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        poster_repo: "PosterRepositoryProtocol | None" = None,
        event_repo: "EventRepositoryProtocol | None" = None,
        provider_registry: EnrichmentProviderRegistry | None = None,
        entity_cache: EntityCache | None = None,
        entity_validator: EntityValidator | None = None,
        entity_ranker: EntityRanker | None = None,
        enrichment_runner: EntityEnrichmentRunner | None = None,
        entity_store: EnrichedEntityStore | None = None,
        context_updater: ContextDocumentUpdater | None = None,
    ) -> None:
        """
        Initialize deep enrichment processor with dependency injection.

        DIP: All dependencies can be injected for testability and flexibility.
        If not provided, creates default implementations for backward compatibility.
        Prefer using ``build_deep_enrichment_processor`` from the ``wiring``
        package for production assembly.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        @param poster_repo: Optional poster repository (DIP)
        @type poster_repo: PosterRepositoryProtocol | None
        @param event_repo: Optional event repository (DIP)
        @type event_repo: EventRepositoryProtocol | None
        @param provider_registry: Optional provider registry (DIP)
        @type provider_registry: EnrichmentProviderRegistry | None
        @param entity_cache: Optional entity cache service (DIP)
        @type entity_cache: EntityCache | None
        @param entity_validator: Optional entity validator (DIP)
        @type entity_validator: EntityValidator | None
        @param entity_ranker: Optional entity ranker service (DIP)
        @type entity_ranker: EntityRanker | None
        @param enrichment_runner: Optional enrichment runner (DIP)
        @type enrichment_runner: EntityEnrichmentRunner | None
        @param entity_store: Optional enriched entity store (DIP)
        @type entity_store: EnrichedEntityStore | None
        @param context_updater: Optional context document updater (DIP)
        @type context_updater: ContextDocumentUpdater | None
        """
        # DIP: Accept injected repositories or create defaults
        if poster_repo is None or event_repo is None:
            from local_pulse.pipeline.enrichment.repositories import (
                EventRepository,
                PosterRepository,
            )

            poster_repo = poster_repo or PosterRepository(db_pool)
            event_repo = event_repo or EventRepository(db_pool)

        super().__init__(
            db_pool,
            config,
            poster_repo=poster_repo,
            event_repo=event_repo,
        )

        # DIP: Accept injected dependencies or create defaults
        self.entity_cache = entity_cache or self._build_entity_cache(db_pool, config)
        self.entity_validator = entity_validator or self._build_entity_validator()

        # SRP: Entity ranking is now delegated to EntityRanker
        self._entity_ranker = entity_ranker or self._build_entity_ranker(self.entity_validator)

        # DIP + OCP: Use injected registry or create default with Spotify
        self._provider_registry = self._resolve_provider_registry(
            provider_registry,
            config,
        )

        self._enrichment_runner = enrichment_runner or self._build_enrichment_runner(
            entity_cache=self.entity_cache,
            entity_validator=self.entity_validator,
            provider_registry=self._provider_registry,
        )
        self._entity_store = entity_store or self._build_entity_store(db_pool)
        self._context_updater = context_updater or self._build_context_updater(db_pool)

        # Keep spotify_extractor reference for backward compatibility with tests
        # that directly access it (will be deprecated)
        self.spotify_extractor = self._get_spotify_extractor_from_registry()

        self._log_startup_info()

    def _build_entity_cache(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
    ) -> EntityCache:
        return EntityCache(db_pool, config.entity_cache_ttl_days)

    def _build_entity_validator(self) -> EntityValidator:
        return EntityValidator()

    def _build_entity_ranker(self, validator: EntityValidator) -> EntityRanker:
        return EntityRanker(validator)

    def _resolve_provider_registry(
        self,
        provider_registry: EnrichmentProviderRegistry | None,
        config: WorkerConfig,
    ) -> EnrichmentProviderRegistry:
        if provider_registry is not None:
            return provider_registry
        return self._create_default_registry(config)

    def _build_enrichment_runner(
        self,
        *,
        entity_cache: EntityCache,
        entity_validator: EntityValidator,
        provider_registry: EnrichmentProviderRegistry,
    ) -> EntityEnrichmentRunner:
        return EntityEnrichmentRunner(
            entity_cache=entity_cache,
            entity_validator=entity_validator,
            provider_registry=provider_registry,
        )

    def _build_entity_store(self, db_pool: asyncpg.Pool) -> EnrichedEntityStore:
        return EnrichedEntityStore(db_pool)

    def _build_context_updater(self, db_pool: asyncpg.Pool) -> ContextDocumentUpdater:
        matcher_gate = None
        if self.config.openrouter_api_key and self.config.matcher_model:
            matcher_client = OpenRouterClient(
                api_key=self.config.openrouter_api_key,
                model=self.config.matcher_model,
            )
            matcher_gate = ContextMatcherGate(matcher_client)
        return ContextDocumentUpdater(db_pool, matcher_gate=matcher_gate)

    def _log_startup_info(self) -> None:
        provider_names = [p.provider_name for p in self._provider_registry.get_all_providers()]
        logger.info("🚀 Entity Enrichment Processor initialized")
        logger.info(f"   Providers: {', '.join(provider_names) if provider_names else 'none'}")

    def _create_default_registry(self, config: WorkerConfig) -> EnrichmentProviderRegistry:
        """
        Create default provider registry based on config.

        OCP: New providers can be added here without modifying other methods.

        @param config: Worker configuration with API credentials
        @type config: WorkerConfig
        @return: Registry with available providers
        @rtype: EnrichmentProviderRegistry
        """
        registry = EnrichmentProviderRegistry()
        provider_factories = self._build_music_provider_factories(config)
        self._register_provider_factories(registry, provider_factories)
        self._register_non_music_providers(registry)

        # OCP: Future providers can be added here via _build_music_provider_factories
        # or _register_non_music_providers.
        return registry

    def _build_music_provider_factories(self, config: WorkerConfig) -> list[ProviderFactorySpec]:
        provider_factories: list[ProviderFactorySpec] = []

        # Register Spotify provider if credentials available
        if config.spotify_client_id and config.spotify_client_secret:
            provider_factories.append(
                ProviderFactorySpec(
                    provider_name="Spotify",
                    factory=lambda: SpotifyEnrichmentProvider(
                        spotify_extractor=SpotifyExtractor(
                            client_id=config.spotify_client_id,
                            client_secret=config.spotify_client_secret,
                        ),
                        entity_validator=self.entity_validator,
                    ),
                )
            )

        # Register SoundCloud provider if credentials available
        if config.soundcloud_client_id and config.soundcloud_client_secret:
            provider_factories.append(
                ProviderFactorySpec(
                    provider_name="SoundCloud",
                    factory=lambda: SoundCloudEnrichmentProvider(
                        soundcloud_extractor=SoundCloudExtractor(
                            client_id=config.soundcloud_client_id,
                            client_secret=config.soundcloud_client_secret,
                            timeout=config.soundcloud_timeout_seconds,
                        ),
                        entity_validator=self.entity_validator,
                    ),
                )
            )

        return provider_factories

    def _register_provider_factories(
        self,
        registry: EnrichmentProviderRegistry,
        provider_factories: list[ProviderFactorySpec],
    ) -> None:
        for provider_factory in provider_factories:
            try:
                registry.register(provider_factory.factory())
                logger.info("   Registered %s provider", provider_factory.provider_name)
            except Exception as exc:
                logger.warning(
                    "   %s not available: %s",
                    provider_factory.provider_name,
                    exc,
                )

    def _register_non_music_providers(self, registry: EnrichmentProviderRegistry) -> None:
        non_music_providers = [
            InstagramEnrichmentProvider(),
            EventPlatformEnrichmentProvider(),
            WebsiteMetadataEnrichmentProvider(),
            WikipediaEnrichmentProvider(),
        ]

        # Lightweight non-music providers (URL-based, low-cost)
        for provider in non_music_providers:
            registry.register(provider)

    def _get_spotify_extractor_from_registry(self) -> SpotifyExtractor | None:
        """
        Get SpotifyExtractor from the registered Spotify provider.

        @return: SpotifyExtractor instance or None
        @rtype: SpotifyExtractor | None
        """
        for provider in self._provider_registry.get_all_providers():
            if provider.provider_name == "spotify":
                extractor = getattr(provider, "extractor", None)
                if extractor is not None:
                    return extractor
        return None

    @property
    def stage_name(self) -> str:
        """Return stage name for logging and cost tracking."""
        return "deep_enrichment"

    def _get_final_status(self) -> str:
        """Return status to set on successful completion."""
        return "enriched"

    def _create_error_result(
        self,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> "DeepEnrichmentResult":
        """Create error result for this stage."""
        return DeepEnrichmentResult(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )

    async def _execute(
        self,
        poster_id: str,
        run_id: str,
        *,
        force: bool = False,
    ) -> DeepEnrichmentResult:
        """
        Execute Stage 3 Deep Enrichment logic.

        Called by BaseEnrichmentProcessor.process() which handles timing,
        logging, error wrapping, and cost flushing.

        @param poster_id: UUID of poster to process
        @type poster_id: str
        @param run_id: Unique run identifier
        @type run_id: str
        @param force: If True, bypass entity cache and force re-enrichment
        @type force: bool
        @return: DeepEnrichmentResult with processing status
        @rtype: DeepEnrichmentResult
        """
        stage = self.stage_name

        # Step 1: Load vision data and poster metadata
        vision_data = await self._load_vision_data(poster_id)
        if not vision_data:
            return DeepEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error="No vision data found - run Stage 2 first",
            )

        poster_metadata = await self._load_poster_metadata(poster_id)
        if not poster_metadata:
            return DeepEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error="Poster not found",
            )

        search_context, event_location, event_title, performers = self._extract_event_context(
            vision_data
        )

        # Extract region from location_hint for cache partitioning
        location_hint = poster_metadata.get("location_hint")
        region_code = poster_metadata.get("region")
        region = self._extract_region(location_hint or event_location, region_code=region_code)
        user_provided_urls = poster_metadata.get("user_provided_urls")

        # Step 2: Get top entities (excluding venues)
        # Per architecture: LLM should rank entities, but we use vision's importance_score
        # which is already a ranking based on visual prominence
        entities = vision_data["entities"]
        top_entities = self._select_top_entities(
            entities,
            event_title=event_title,
            performers=performers,
        )

        if not top_entities:
            logger.warning("No entities to enrich")
            return DeepEnrichmentResult(
                success=True,
                poster_id=poster_id,
                entities_enriched=0,
            )

        logger.info(f"   Enriching {len(top_entities)} top entities (from {len(entities)} total)")

        # Step 3: Enrich each entity with cache (SRP: delegated to private method)
        enrichment_context = EnrichmentContext(
            region=region,
            location_hint=location_hint,
            user_provided_urls=user_provided_urls,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            force=force,
            search_context=search_context,
        )
        enriched_entities, cache_hits, cache_misses = await self._enrichment_runner.enrich_entities(
            top_entities,
            context=enrichment_context,
        )

        # Get context document for Spotify section appending
        context_document = vision_data.get("context_document", "")

        await self._entity_store.store_entities(poster_id, enriched_entities)
        await self._append_enrichment_sections(
            poster_id=poster_id,
            context_document=context_document,
            enriched_entities=enriched_entities,
        )

        # NOTE: Status updates and cost flushing handled by BaseEnrichmentProcessor.process()

        return DeepEnrichmentResult(
            success=True,
            poster_id=poster_id,
            entities_enriched=len(enriched_entities),
            cache_hits=cache_hits,
            cache_misses=cache_misses,
        )

    def _extract_event_context(
        self, vision_data: dict[str, Any]
    ) -> tuple[str, str | None, str, list[Any]]:
        """Extract search context, location, title, and performers from vision data."""
        vision_context = vision_data.get("vision_context", {})
        search_context = vision_context.get("search_context", "")

        events_raw = vision_data.get("events", [])
        events = events_raw if isinstance(events_raw, list) else []
        event_location = events[0].get("location") if events else None
        event_title = events[0].get("title", "") if events else ""
        performers = events[0].get("performers", []) if events else []
        performers_list = performers if isinstance(performers, list) else []

        return search_context, event_location, event_title, performers_list

    def _select_top_entities(
        self,
        entities: list[dict[str, Any]],
        *,
        event_title: str,
        performers: list[Any],
    ) -> list[dict[str, Any]]:
        ranking_result: EntityRankingResult = self._entity_ranker.rank_entities(
            entities,
            event_title=event_title,
            performers=performers,
        )
        top_entities = ranking_result.top_entities

        if len(top_entities) < ranking_result.candidate_count:
            logger.info(
                f"   Limited to top {len(top_entities)} entities "
                f"(from {len(entities)} total, {ranking_result.candidate_count} candidates)"
            )

        return top_entities

    async def _append_enrichment_sections(
        self,
        *,
        poster_id: str,
        context_document: str,
        enriched_entities: list[dict[str, Any]],
    ) -> None:
        logger.info("Updating context_document with enrichment sections...")
        _, enrichments_added = await self._context_updater.append_spotify_sections(
            poster_id=poster_id,
            context_document=context_document,
            enriched_entities=enriched_entities,
        )

        if enrichments_added > 0:
            logger.info("Context document updated with %s enrichment section(s)", enrichments_added)
        else:
            logger.info("No enrichment sections to add to context document")

    async def _load_vision_data(self, poster_id: str) -> dict[str, Any] | None:
        """
        Load vision analysis data from database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Vision data dict or None
        @rtype: Optional[Dict[str, Any]]
        """
        query = """
            SELECT
                extracted_entities,
                extracted_events,
                vision_context,
                poster_text,
                context_document
            FROM vision_analysis
            WHERE poster_id = $1
            LIMIT 1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        return {
            "entities": json.loads(row["extracted_entities"]) if row["extracted_entities"] else [],
            "events": json.loads(row["extracted_events"]) if row["extracted_events"] else [],
            "vision_context": json.loads(row["vision_context"]) if row["vision_context"] else {},
            "poster_text": row["poster_text"] or "",
            "context_document": row["context_document"] or "",
        }

    async def _load_poster_metadata(self, poster_id: str) -> dict[str, Any] | None:
        """
        Load poster metadata including location_hint.

        NOTE: This overrides BaseEnrichmentProcessor._load_poster_metadata to select
        only the fields needed for deep enrichment (location_hint, region, user_provided_urls).
        This is an acceptable use of inheritance per the base class documentation:
        "Subclasses can override if they need different fields."

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Poster metadata dict or None
        @rtype: Optional[Dict[str, Any]]
        """
        query = """
            SELECT location_hint, region, user_provided_urls
            FROM posters
            WHERE poster_id = $1
            LIMIT 1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        return dict(row)

    def _extract_region(self, location_hint: str | None, *, region_code: str | None = None) -> str:
        """
        Extract region identifier from location_hint for cache partitioning.

        Uses the location_hint directly as the region identifier to properly
        partition the entity cache by geography. This allows the same entity
        name in different cities to be cached separately.

        @param location_hint: User-provided location hint (e.g., "Utrecht", "Berlin")
        @type location_hint: Optional[str]
        @return: Region identifier (location_hint normalized, or "global" if none)
        @rtype: str
        """
        if not location_hint:
            if region_code and region_code.strip().lower() != UNKNOWN_REGION:
                return region_code.strip().lower()
            return "global"

        region_hint = location_hint.strip()
        region_hint = region_hint.split(",")[0].strip()
        region_hint = re.sub(r"\d+", "", region_hint).strip()

        if len(region_hint) < MIN_CITY_NAME_LENGTH:
            return "global"

        return region_hint.lower()
