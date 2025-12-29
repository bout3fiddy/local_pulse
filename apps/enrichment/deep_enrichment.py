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
from dataclasses import dataclass
from typing import Any, Optional

import asyncpg

from apps.enrichment.config import WorkerConfig
from apps.enrichment.context import append_spotify_section
from apps.enrichment.core.base_processor import BaseEnrichmentProcessor
from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.enrichment.protocols import EnrichmentProviderRegistry
from apps.enrichment.services.entity_cache import EntityCache
from apps.enrichment.services.entity_validator import EntityValidator
from apps.enrichment.services.spotify_provider import (
    SpotifyEnrichmentProvider,  # Used in _create_default_registry
)
from apps.shared.constants import MIN_MEANINGFUL_DESCRIPTION_LENGTH
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


# =============================================================================
# Entity Ranking Service (SRP: Single responsibility for entity filtering/ranking)
# =============================================================================


class EntityRanker:
    """
    Service responsible for filtering and ranking entities for enrichment.

    SRP: This class has a single responsibility - selecting and ranking
    the top entities from vision analysis results.

    Filtering rules:
        1. Exclude venues (handled by Google Places in Stage 2)
        2. Exclude entities matching event title (low enrichment value)
        3. Separate event-type entities for description merging
        4. Sort by importance_score (vision's ranking)
        5. Limit to max_count (default: 5)
    """

    def __init__(self, entity_validator: EntityValidator):
        """
        Initialize entity ranker with validator.

        @param entity_validator: Validator for entity name matching
        @type entity_validator: EntityValidator
        """
        self._validator = entity_validator

    def get_top_entities(
        self,
        entities: list[dict[str, Any]],
        max_count: int = 5,
        event_title: str = "",
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Get top N entities by importance_score, excluding venues and title-matching entities.

        @param entities: List of entities from vision analysis
        @type entities: list[dict[str, Any]]
        @param max_count: Maximum number of entities to return (default: 5)
        @type max_count: int
        @param event_title: Event title to filter out matching entities
        @type event_title: str
        @return: Tuple of (top N entities sorted by importance_score, event-type entities)
        @rtype: tuple[list[dict[str, Any]], list[dict[str, Any]]]
        """
        if not entities:
            return [], []

        # Step 1: Filter out venues (handled by Google Places in Stage 2)
        non_venue_entities = self._filter_venues(entities)

        # Step 2: Separate event-type entities
        event_type_entities = self._extract_event_entities(non_venue_entities)
        non_venue_entities = [
            e for e in non_venue_entities if e.get("entity_type", "").lower() != "event"
        ]

        # Step 3: Filter entities matching event title
        non_venue_entities = self._filter_title_matches(non_venue_entities, event_title)

        # Step 4: Sort and limit
        top_entities = self._sort_and_limit(non_venue_entities, max_count)

        # Log ranking details
        self._log_ranking(top_entities)

        return top_entities, event_type_entities

    def _filter_venues(self, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Filter out venue entities."""
        non_venue = [
            e for e in entities if not EntityType.normalize(e.get("entity_type", "")).is_venue
        ]
        logger.info(f"   Filtered {len(non_venue)} non-venue entities from {len(entities)} total")
        return non_venue

    def _extract_event_entities(self, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Extract event-type entities for description merging."""
        event_entities = [e for e in entities if e.get("entity_type", "").lower() == "event"]
        if event_entities:
            logger.info(
                f"   Found {len(event_entities)} event-type entities to merge into event description"
            )
        return event_entities

    def _filter_title_matches(
        self, entities: list[dict[str, Any]], event_title: str
    ) -> list[dict[str, Any]]:
        """Filter out entities that match the event title."""
        if not event_title:
            return entities

        filtered = [
            e
            for e in entities
            if not self._validator.is_title_match(e.get("name", ""), event_title)
        ]
        if len(filtered) < len(entities):
            logger.info(
                f"   Filtered out {len(entities) - len(filtered)} entities matching event title"
            )
        return filtered

    def _sort_and_limit(
        self, entities: list[dict[str, Any]], max_count: int
    ) -> list[dict[str, Any]]:
        """Sort by importance_score and limit to max_count."""
        sorted_entities = sorted(
            entities, key=lambda e: e.get("importance_score", 0.5), reverse=True
        )
        return sorted_entities[:max_count]

    def _log_ranking(self, top_entities: list[dict[str, Any]]) -> None:
        """Log ranking details for debugging."""
        if top_entities:
            logger.info(f"   Top {len(top_entities)} entities by importance_score:")
            for i, entity in enumerate(top_entities, 1):
                score = entity.get("importance_score", 0.5)
                logger.info(
                    f"     {i}. {entity.get('name')} ({entity.get('entity_type')}) - score: {score:.2f}"
                )


@dataclass
class DeepEnrichmentResult:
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

    success: bool
    poster_id: str
    entities_enriched: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    processing_time: float = 0.0
    error: Optional[str] = None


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
        provider_registry: EnrichmentProviderRegistry | None = None,
        entity_cache: EntityCache | None = None,
        entity_validator: EntityValidator | None = None,
        entity_ranker: EntityRanker | None = None,
    ):
        """
        Initialize deep enrichment processor with dependency injection.

        DIP: All dependencies can be injected for testability and flexibility.
        If not provided, creates default implementations for backward compatibility.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        @param provider_registry: Optional provider registry (DIP)
        @type provider_registry: EnrichmentProviderRegistry | None
        @param entity_cache: Optional entity cache service (DIP)
        @type entity_cache: EntityCache | None
        @param entity_validator: Optional entity validator (DIP)
        @type entity_validator: EntityValidator | None
        @param entity_ranker: Optional entity ranker service (DIP)
        @type entity_ranker: EntityRanker | None
        """
        # DIP: Create repositories for base class
        from apps.enrichment.repositories import EventRepository, PosterRepository

        super().__init__(
            db_pool,
            config,
            poster_repo=PosterRepository(db_pool),
            event_repo=EventRepository(db_pool),
        )

        # DIP: Accept injected dependencies or create defaults
        self.entity_cache = entity_cache or EntityCache(db_pool, config.entity_cache_ttl_days)
        self.entity_validator = entity_validator or EntityValidator()

        # SRP: Entity ranking is now delegated to EntityRanker
        self._entity_ranker = entity_ranker or EntityRanker(self.entity_validator)

        # DIP + OCP: Use injected registry or create default with Spotify
        if provider_registry is not None:
            self._provider_registry = provider_registry
        else:
            self._provider_registry = self._create_default_registry(config)

        # Keep spotify_extractor reference for backward compatibility with tests
        # that directly access it (will be deprecated)
        self.spotify_extractor = self._get_spotify_extractor_from_registry()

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

        # Register Spotify provider if credentials available
        if config.spotify_client_id and config.spotify_client_secret:
            try:
                extractor = SpotifyExtractor(
                    client_id=config.spotify_client_id,
                    client_secret=config.spotify_client_secret,
                )
                provider = SpotifyEnrichmentProvider(
                    spotify_extractor=extractor,
                    entity_validator=self.entity_validator,
                )
                registry.register(provider)
                logger.info("   Registered Spotify provider")
            except Exception as e:
                logger.warning(f"   Spotify not available: {e}")

        # OCP: Future providers can be added here:
        # if config.bandcamp_api_key:
        #     registry.register(BandcampEnrichmentProvider(...))

        return registry

    def _get_spotify_extractor_from_registry(self) -> SpotifyExtractor | None:
        """
        Get SpotifyExtractor from registry for backward compatibility.

        This exists for tests that directly access self.spotify_extractor.
        Prefer using the provider registry pattern instead.

        Uses get_extractor() polymorphic method instead of isinstance() checks
        for LSP compliance.

        @return: SpotifyExtractor instance or None
        @rtype: SpotifyExtractor | None
        """
        for provider in self._provider_registry.get_all_providers():
            if provider.provider_name == "spotify":
                extractor = provider.get_extractor()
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

        # Extract search_context from vision_context for disambiguation
        vision_context = vision_data.get("vision_context", {})
        search_context = vision_context.get("search_context", "")

        # Extract region from location_hint for cache partitioning
        region = self._extract_region(poster_metadata.get("location_hint"))
        location_hint = poster_metadata.get("location_hint")
        user_provided_urls = poster_metadata.get("user_provided_urls")

        # Step 2: Get top 5 entities (excluding venues)
        # Per architecture: LLM should rank entities, but we use vision's importance_score
        # which is already a ranking based on visual prominence
        entities = vision_data["entities"]
        # Get event title from vision data for filtering
        events = vision_data.get("events", [])
        event_title = events[0].get("title", "") if events else ""
        # SRP: Delegate entity ranking to EntityRanker service
        top_entities, event_type_entities = self._entity_ranker.get_top_entities(
            entities, max_count=5, event_title=event_title
        )

        if len(top_entities) < len(
            [e for e in entities if not EntityType.normalize(e.get("entity_type", "")).is_venue]
        ):
            logger.info(
                f"   Limited to top {len(top_entities)} entities "
                f"(from {len(entities)} total, max 5)"
            )

        if not top_entities:
            logger.warning("No entities to enrich")
            await self.poster_repo.update_status(poster_id, "enriched")
            return DeepEnrichmentResult(
                success=True,
                poster_id=poster_id,
                entities_enriched=0,
            )

        logger.info(f"   Enriching {len(top_entities)} top entities (from {len(entities)} total)")

        # Step 3: Enrich each entity with cache (SRP: delegated to private method)
        enriched_entities, cache_hits, cache_misses = await self._enrich_entities(
            top_entities,
            region=region,
            location_hint=location_hint,
            user_provided_urls=user_provided_urls,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            force=force,
            search_context=search_context,
        )

        # Get context document for Spotify section appending
        context_document = vision_data.get("context_document", "")

        # Step 4: Store enriched entities to database
        await self._store_enriched_entities(poster_id, enriched_entities)

        # Step 4c: Append enrichment data to context_document
        logger.info("📝 Step 4c: Updating context_document with enrichment sections...")
        updated_context_doc = context_document
        enrichments_added = 0

        for entity in enriched_entities:
            spotify_data = entity.get("spotify", {})
            if spotify_data and spotify_data.get("url"):
                updated_context_doc = append_spotify_section(
                    updated_context_doc,
                    entity["name"],
                    spotify_data,
                )
                enrichments_added += 1

        if enrichments_added > 0:
            await self._update_context_document(poster_id, updated_context_doc)
            logger.info(
                f"✅ Context document updated with {enrichments_added} enrichment section(s)"
            )
        else:
            logger.info("   No enrichment sections to add to context document")

        # Step 5: Update poster status
        await self.poster_repo.update_status(poster_id, "enriched")

        # NOTE: Cost flushing and completion logging handled by BaseEnrichmentProcessor.process()

        return DeepEnrichmentResult(
            success=True,
            poster_id=poster_id,
            entities_enriched=len(enriched_entities),
            cache_hits=cache_hits,
            cache_misses=cache_misses,
        )

    # NOTE: _get_top_entities logic extracted to EntityRanker class (SRP compliance)

    def _merge_event_descriptions(
        self, events: list[dict[str, Any]], event_type_entities: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """
        Merge descriptions from event-type entities into the main event description.

        Event-type entities that match the poster's event title contain valuable
        context about the event series that should be part of the event description,
        not displayed as a separate "performer".

        @param events: List of event dictionaries from vision analysis
        @type events: List[Dict[str, Any]]
        @param event_type_entities: List of event-type entities (may be enriched with descriptions)
        @type event_type_entities: List[Dict[str, Any]]
        @return: Updated events list with merged descriptions
        @rtype: List[Dict[str, Any]]
        """
        if not event_type_entities or not events:
            return events

        # Collect descriptions from event-type entities
        extra_descriptions = []
        for entity in event_type_entities:
            desc = entity.get("description", "").strip()
            if (
                desc and len(desc) > MIN_MEANINGFUL_DESCRIPTION_LENGTH
            ):  # Only meaningful descriptions
                extra_descriptions.append(desc)

        if not extra_descriptions:
            return events

        # Merge into first event's description only (for multi-day/series events, this is the main event)
        merged_desc = "\n\n".join(extra_descriptions)
        if events:
            existing_desc = events[0].get("description", "").strip()
            if existing_desc:
                events[0]["description"] = f"{existing_desc}\n\n{merged_desc}"
            else:
                events[0]["description"] = merged_desc
        logger.info(f"   Merged {len(extra_descriptions)} event-type descriptions into first event")

        return events

    async def _load_vision_data(self, poster_id: str) -> Optional[dict[str, Any]]:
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

    async def _load_poster_metadata(self, poster_id: str) -> Optional[dict[str, Any]]:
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
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        return dict(row)

    def _extract_region(self, location_hint: Optional[str]) -> str:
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
            return "global"

        # Use location_hint directly as region (normalized to lowercase)
        # This properly partitions cache by city/region
        return location_hint.strip().lower()

    async def _enrich_entities(
        self,
        entities: list[dict[str, Any]],
        *,
        region: str,
        location_hint: Optional[str] = None,
        user_provided_urls: Optional[list[str]] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        force: bool = False,
        search_context: str = "",
    ) -> tuple[list[dict[str, Any]], int, int]:
        """
        Enrich entities with caching and quality filtering.

        SRP: Single responsibility - enrichment loop with cache stats tracking.

        @param entities: List of entities to enrich
        @type entities: list[dict[str, Any]]
        @param region: Region code for cache lookup
        @type region: str
        @param location_hint: User-provided location hint
        @type location_hint: Optional[str]
        @param user_provided_urls: User-provided URLs for context
        @type user_provided_urls: Optional[list[str]]
        @param poster_id: UUID of poster being processed
        @type poster_id: Optional[str]
        @param run_id: Unique run identifier
        @type run_id: Optional[str]
        @param stage: Processing stage name
        @type stage: Optional[str]
        @param force: If True, bypass entity cache
        @type force: bool
        @param search_context: Context for disambiguation
        @type search_context: str
        @return: Tuple of (enriched_entities, cache_hits, cache_misses)
        @rtype: tuple[list[dict[str, Any]], int, int]
        """
        enriched_entities: list[dict[str, Any]] = []
        cache_hits = 0
        cache_misses = 0

        for entity in entities:
            entity_name = entity["name"]
            entity_type = entity["entity_type"]
            importance_score = entity.get("importance_score", 0.5)

            logger.info(
                f"   Processing: {entity_name} ({entity_type}, importance={importance_score:.2f})"
            )

            # Enrich with cache check (unless force mode)
            enriched_data = await self._enrich_with_cache(
                entity,
                region,
                location_hint,
                user_provided_urls=user_provided_urls,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
                force=force,
                search_context=search_context,
            )

            if enriched_data.get("from_cache"):
                cache_hits += 1
                logger.info("     ✅ Cache HIT")
            else:
                cache_misses += 1
                logger.info("     🔄 Cache MISS - enriched")

            if not self.entity_validator.has_useful_content(enriched_data):
                logger.info("     ❌ Filtered out (filler/low quality)")
                continue

            # Build enriched entity dict
            enriched_entity = {
                "name": entity_name,
                "entity_type": entity_type,
                "importance_score": importance_score,
                "confidence": entity.get("confidence", 0.9),
                "description": enriched_data.get("description", ""),
                "spotify": enriched_data.get("spotify", {}),
                "social_media": enriched_data.get("social_media", {}),
                "google_places": enriched_data.get("google_places", {}),
                "search_query": entity.get("search_query", entity_name),
            }
            enriched_entities.append(enriched_entity)

        return enriched_entities, cache_hits, cache_misses

    async def _enrich_with_cache(
        self,
        entity: dict[str, Any],
        region: str,
        location_hint: Optional[str] = None,
        user_provided_urls: Optional[list[str]] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        *,
        force: bool = False,
        search_context: str = "",
    ) -> dict[str, Any]:
        """
        Enrich entity with cache lookup.

        @param entity: Entity to enrich
        @type entity: Dict[str, Any]
        @param region: Region code for cache lookup
        @type region: str
        @param force: If True, bypass cache and force re-enrichment
        @type force: bool
        @return: Enriched entity data
        @rtype: Dict[str,Any]
        """
        normalized_name = entity["name"].lower().strip()
        entity_type = entity["entity_type"]

        if not force:
            cached = await self.entity_cache.get(normalized_name, entity_type, region)
            if cached and self.entity_cache.is_fresh(cached.last_enriched_at):
                await self.entity_cache.increment_hit_count(cached.id)
                enriched_data = self.entity_cache.parse_cached_data(cached).copy()
                enriched_data["from_cache"] = True
                return enriched_data

        if force:
            logger.info(f"     🔄 FORCE MODE - bypassing cache for: {entity['name']}")
        enriched_data = await self._run_enrichment_providers(
            entity,
            region,
            location_hint=location_hint,
            user_provided_urls=user_provided_urls,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            search_context=search_context,
        )
        enriched_data["from_cache"] = False

        await self.entity_cache.store(normalized_name, entity_type, region, enriched_data)

        return enriched_data

    async def _run_enrichment_providers(
        self,
        entity: dict[str, Any],
        region: str,  # noqa: ARG002
        location_hint: Optional[str] = None,  # noqa: ARG002
        user_provided_urls: Optional[list[str]] = None,  # noqa: ARG002
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        search_context: str = "",  # noqa: ARG002
    ) -> dict[str, Any]:
        """
        Run enrichment providers using the registry pattern (OCP compliance).

        OCP: New providers can be added to the registry without modifying this method.
        The method iterates over all registered providers that can handle the entity type.

        @param entity: Entity to enrich
        @type entity: Dict[str, Any]
        @param region: Region code for geolocation (unused, kept for API compatibility)
        @type region: str
        @return: Enriched data dict
        @rtype: Dict[str, Any]
        """
        entity_type = entity.get("entity_type", "")

        enriched = {"description": "", "spotify": {}, "social_media": {}, "google_places": {}}

        # OCP: Get all providers that can handle this entity type
        providers = self._provider_registry.get_providers_for(entity_type)

        for provider in providers:
            try:
                result = await provider.enrich(
                    entity,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

                if result is not None:
                    # Map provider results to enriched data structure
                    if result.provider_name == "spotify":
                        enriched["spotify"] = result.provider_data
                    elif result.provider_name == "bandcamp":
                        # Future: bandcamp provider
                        enriched["social_media"]["bandcamp"] = result.provider_data
                    elif result.provider_name == "soundcloud":
                        # Future: soundcloud provider
                        enriched["social_media"]["soundcloud"] = result.provider_data
                    # OCP: New providers can add their data here without modifying this code

                    if result.description:
                        enriched["description"] = result.description

            except Exception as e:
                logger.warning(f"     ⚠️  Provider {provider.provider_name} failed: {e}")

        return enriched

    async def _store_enriched_entities(
        self, poster_id: str, enriched_entities: list[dict[str, Any]]
    ) -> None:
        """
        Store enriched entities to database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param enriched_entities: List of enriched entity dicts
        @type enriched_entities: List[Dict[str, Any]]
        """
        if not enriched_entities:
            return

        async with self.db_pool.acquire() as conn, conn.transaction():
            for entity in enriched_entities:
                await conn.execute(
                    """
                        INSERT INTO entities (
                            poster_id, name, entity_type, confidence,
                            description, event_role, search_query,
                            social_media, spotify, google_places,
                            enriched_at, enrichment_version
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, NOW(), $11)
                        ON CONFLICT (poster_id, name, entity_type) DO UPDATE SET
                            confidence = EXCLUDED.confidence,
                            description = EXCLUDED.description,
                            event_role = EXCLUDED.event_role,
                            search_query = EXCLUDED.search_query,
                            social_media = EXCLUDED.social_media,
                            spotify = EXCLUDED.spotify,
                            google_places = EXCLUDED.google_places,
                            enriched_at = EXCLUDED.enriched_at,
                            enrichment_version = EXCLUDED.enrichment_version,
                            updated_at = NOW()
                    """,
                    poster_id,
                    entity["name"],
                    entity["entity_type"],
                    entity.get("confidence", 0.9),
                    entity.get("description", ""),
                    entity.get("event_role"),  # Can be None
                    entity.get("search_query", ""),
                    json.dumps(entity.get("social_media", {})),
                    json.dumps(entity.get("spotify", {})),
                    json.dumps(entity.get("google_places", {})),
                    "v3_deep_enrichment",
                )

        logger.info(f"💾 Stored {len(enriched_entities)} enriched entities")

    # NOTE: _store_events_from_vision removed - use self.event_repo.store_events() instead
    # NOTE: _update_poster_status removed - use self.poster_repo.update_status() instead

    async def _update_context_document(self, poster_id: str, context_document: str) -> None:
        """
        Update context_document in vision_analysis table with enrichment sections.

        This updates the context document to include Spotify and other enrichment
        data that will be used by the LLM compiler in Stage 3.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param context_document: Updated context document with enrichment sections
        @type context_document: str
        """
        query = """
            UPDATE vision_analysis
            SET context_document = $1,
                updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, context_document, poster_id)

        logger.debug(
            f"Context document updated for poster_id={poster_id} ({len(context_document)} chars)"
        )
