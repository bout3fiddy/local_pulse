"""
Deep Enrichment Processor - Stage 3 of the 3-Stage Pipeline (Entity Enrichment)

Purpose:
    Enriches the Top 5 entities (ranked by vision's importance_score) with:
    - Entity cache lookup (enrich once, never more)
    - Spotify enrichment (for musical entities)
    - Quality filtering (LLM-as-judge approach)

    This stage adds Spotify embeds and artist metadata to entities.
    The enrichment data is APPENDED to the context_document for the
    LLM compiler (Stage 4) to use.

Architecture:
    1. Load vision data (entities with importance_score)
    2. Filter out venues (handled by Google Places in Stage 2)
    3. Sort by importance_score, take top 5
    4. For each entity: check cache → enrich if miss → store to cache
    5. Append enrichment data to context_document
    6. Store enriched entities to database

Design Decisions:
    - Aggressive caching (30-day freshness, hit tracking)
    - Top 5 only (vision already ranked by importance)
    - Context document is updated with enrichment sections for compiler
    - No external web search (removed Exa - cost savings, signal-to-noise)
    - Extends BaseEnrichmentProcessor for DRY compliance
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
from apps.enrichment.services.entity_cache import EntityCache
from apps.enrichment.services.entity_validator import EntityValidator
from apps.shared.constants import MIN_MEANINGFUL_DESCRIPTION_LENGTH
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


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
    """

    def __init__(self, db_pool: asyncpg.Pool, config: WorkerConfig):
        """
        Initialize deep enrichment processor.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        """
        super().__init__(db_pool, config)

        self.entity_cache = EntityCache(db_pool, config.entity_cache_ttl_days)
        self.entity_validator = EntityValidator()

        self.spotify_extractor = None
        if config.spotify_client_id and config.spotify_client_secret:
            try:
                self.spotify_extractor = SpotifyExtractor(
                    client_id=config.spotify_client_id, client_secret=config.spotify_client_secret
                )
            except Exception as e:
                logger.warning(f"Spotify not available: {e}")

        logger.info("🚀 Entity Enrichment Processor initialized")
        logger.info(f"   Spotify: {'✅' if self.spotify_extractor else '❌'}")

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
        top_entities, event_type_entities = self._get_top_entities(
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

        # Step 3: Enrich each entity with cache
        enriched_entities = []
        cache_hits = 0
        cache_misses = 0

        for entity in top_entities:
            entity_name = entity["name"]
            entity_type = entity["entity_type"]
            importance_score = entity.get("importance_score", 0.5)

            logger.info(
                f"   Processing: {entity_name} "
                f"({entity_type}, importance={importance_score:.2f})"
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

            # Store enriched entity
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

        # NOTE: Event-type entity enrichment removed - the results were never used
        # because the code that merged descriptions into events (lines 299-306) is disabled.
        # See: DEPRECATED comment below about events table writes.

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

    def _get_top_entities(
        self, entities: list[dict[str, Any]], max_count: int = 5, event_title: str = ""
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Get top N entities by importance_score, excluding venues, title-matching entities, and event-type entities.

        Venues are handled by Google Places in Stage 2, so we skip them here.
        Entities matching the event title are filtered out as they add no enrichment value.
        Event-type entities are separated out so their descriptions can be merged into the event description.
        Limits to max_count entities (default 5) as per architecture spec.

        @param entities: List of entities from vision analysis
        @type entities: List[Dict[str, Any]]
        @param max_count: Maximum number of entities to return (default: 5)
        @type max_count: int
        @param event_title: Event title to filter out matching entities
        @type event_title: str
        @return: Tuple of (top N entities sorted by importance_score, event-type entities)
        @rtype: tuple[List[Dict[str, Any]], List[Dict[str, Any]]]
        """
        if not entities:
            return [], []

        # Filter out venues (handled by Google Places in Stage 2)
        non_venue_entities = [
            e for e in entities if not EntityType.normalize(e.get("entity_type", "")).is_venue
        ]

        logger.info(
            f"   Filtered {len(non_venue_entities)} non-venue entities from {len(entities)} total"
        )

        # Separate out event-type entities (their descriptions will be merged into event)
        event_type_entities = [
            e for e in non_venue_entities if e.get("entity_type", "").lower() == "event"
        ]
        if event_type_entities:
            logger.info(
                f"   Found {len(event_type_entities)} event-type entities to merge into event description"
            )

        # Filter out event-type entities from enrichment candidates
        non_venue_entities = [
            e for e in non_venue_entities if e.get("entity_type", "").lower() != "event"
        ]

        # Filter out entities that match event title (low value)
        if event_title:
            filtered_entities = [
                e
                for e in non_venue_entities
                if not self.entity_validator.is_title_match(e.get("name", ""), event_title)
            ]
            if len(filtered_entities) < len(non_venue_entities):
                logger.info(
                    f"   Filtered out {len(non_venue_entities) - len(filtered_entities)} entities matching event title"
                )
            non_venue_entities = filtered_entities

        # Sort by importance_score descending (vision's ranking)
        # Entities without importance_score default to 0.5 (middle priority)
        sorted_entities = sorted(
            non_venue_entities, key=lambda e: e.get("importance_score", 0.5), reverse=True
        )

        # Limit to max_count (but allow fewer if not enough quality entities)
        top_entities = sorted_entities[:max_count]

        # Log ranking details
        if top_entities:
            logger.info(f"   Top {len(top_entities)} entities by importance_score:")
            for i, entity in enumerate(top_entities, 1):
                score = entity.get("importance_score", 0.5)
                logger.info(
                    f"     {i}. {entity.get('name')} ({entity.get('entity_type')}) - score: {score:.2f}"
                )

        return top_entities, event_type_entities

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
        Run enrichment providers (Spotify only - web search removed for cost savings).

        @param entity: Entity to enrich
        @type entity: Dict[str, Any]
        @param region: Region code for geolocation (unused, kept for API compatibility)
        @type region: str
        @return: Enriched data dict
        @rtype: Dict[str, Any]
        """
        entity_name = entity["name"]
        entity_type = entity["entity_type"]

        enriched = {"description": "", "spotify": {}, "social_media": {}, "google_places": {}}

        # Spotify for musical entities
        normalized_type = EntityType.normalize(entity_type)
        if normalized_type.is_musical and self.spotify_extractor:
            known_spotify_url = entity.get("known_urls", {}).get("spotify")
            if known_spotify_url:
                if self.entity_validator.is_valid_spotify_artist_url(known_spotify_url):
                    enriched["spotify"] = {"url": known_spotify_url, "source": "user_provided"}
                    logger.info(f"     🎵 Spotify (user-provided): {known_spotify_url}")
                    return enriched
                else:
                    logger.warning(
                        f"     ⚠️  Invalid Spotify URL rejected (LLM hallucination?): "
                        f"{known_spotify_url} - falling back to API search"
                    )
                    # Don't return - fall through to API search

            try:
                artists = self.spotify_extractor.search_artists(
                    entity_name, limit=5, poster_id=poster_id, run_id=run_id, stage=stage
                )
                if artists:
                    # Find best match (exact match preferred)
                    best_artist = None
                    entity_name_lower = entity_name.lower().strip()

                    for artist in artists:
                        artist_name = artist.get("name", "").lower().strip()
                        if artist_name == entity_name_lower:
                            best_artist = artist
                            break

                    if not best_artist:
                        best_artist = artists[0]

                    artist_id = best_artist.get("id", "")
                    if artist_id:
                        # Fetch full artist details including top tracks for validation
                        try:
                            artist_details = self.spotify_extractor.get_artist_details(
                                artist_id=artist_id,
                                include_top_tracks=True,
                                max_tracks=3,
                                poster_id=poster_id,
                                run_id=run_id,
                                stage=stage,
                            )

                            # Build Spotify data structure
                            spotify_url = f"https://open.spotify.com/artist/{artist_id}"
                            spotify_data = {
                                "url": spotify_url,
                                "uri": best_artist.get("uri", ""),
                                "genres": best_artist.get("genres", []),
                                "followers": artist_details.get("followers", {}).get("total", 0),
                                "popularity": artist_details.get("popularity", 0),
                                "name": best_artist.get("name", entity_name),
                                "top_tracks": artist_details.get("top_tracks", {}).get(
                                    "tracks", []
                                ),
                                "albums": artist_details.get("albums", {}).get("items", []),
                            }

                            # Validate profile has meaningful content
                            if self.spotify_extractor.is_spotify_profile_valid(spotify_data):
                                enriched["spotify"] = spotify_data
                                logger.info(f"     🎵 Spotify: {best_artist.get('name')}")
                            else:
                                logger.warning(
                                    f"     ⚠️  Spotify profile rejected (empty): {best_artist.get('name')} "
                                    f"(followers: {spotify_data.get('followers', 0)}, "
                                    f"popularity: {spotify_data.get('popularity', 0)}, "
                                    f"tracks: {len(spotify_data.get('top_tracks', []))}, "
                                    f"albums: {len(spotify_data.get('albums', []))})"
                                )
                        except Exception as e:
                            logger.warning(
                                f"     ⚠️  Failed to fetch Spotify details for validation: {e}"
                            )
                            # Fallback: use basic data and validate
                            spotify_url = f"https://open.spotify.com/artist/{artist_id}"
                            spotify_data = {
                                "url": spotify_url,
                                "uri": best_artist.get("uri", ""),
                                "genres": best_artist.get("genres", []),
                                "followers": best_artist.get("followers", {}).get("total", 0),
                                "popularity": best_artist.get("popularity", 0),
                                "name": best_artist.get("name", entity_name),
                            }

                            if self.spotify_extractor.is_spotify_profile_valid(spotify_data):
                                enriched["spotify"] = spotify_data
                                logger.info(f"     🎵 Spotify: {best_artist.get('name')}")
                            else:
                                logger.warning(
                                    f"     ⚠️  Spotify profile rejected (empty): {best_artist.get('name')} "
                                    f"(followers: {spotify_data.get('followers', 0)}, "
                                    f"popularity: {spotify_data.get('popularity', 0)})"
                                )
            except Exception as e:
                logger.warning(f"     ⚠️  Spotify search failed: {e}")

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
