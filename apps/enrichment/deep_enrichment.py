"""
Deep Enrichment Processor - Stage 3 of the 3-Stage Pipeline

Purpose:
    Enriches the Top 5 entities (ranked by vision's importance_score) with:
    - Entity cache lookup (enrich once, never more)
    - Spotify enrichment (for musical entities)
    - Google Custom Search with geolocation (gl parameter)
    - Filler text filtering (LLM-as-judge approach)

    This is the "20% polish" stage that adds Spotify embeds, artist bios,
    and social links to the frontend-ready data from Stage 2.

Architecture:
    1. Load vision data (entities with importance_score)
    2. Filter out venues (handled by Google Places in Stage 2)
    3. Sort by importance_score, take top 5
    4. For each entity: check cache → enrich if miss → store to cache
    5. Filter filler text using LLM-as-judge
    6. Store enriched entities to database

Design Decisions:
    - No hardcoded location lists (LLM extracts country code)
    - No hardcoded filler phrases (LLM-as-judge evaluates quality)
    - Aggressive caching (30-day freshness, hit tracking)
    - Top 5 only (vision already ranked by importance)
"""

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import asyncpg

from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.enrichment.consolidator import EnrichmentConsolidator
from apps.enrichment.extractors import WebSearchExtractor, get_web_search_extractor
from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.enrichment.pre_enrichment import normalize_event_date_to_next_occurrence
from apps.enrichment.utils.cost_calculator import get_global_cost_tracker
from apps.shared.constants import (
    MIN_CONTEXT_DOCUMENT_LENGTH,
    MIN_MEANINGFUL_DESCRIPTION_LENGTH,
    MIN_NAME_LENGTH_FOR_SUBSTRING,
    NAME_OVERLAP_THRESHOLD,
)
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


class DeepEnrichmentProcessor:
    """
    Stage 3 Deep Enrichment Processor.

    Enriches Top 5 entities with caching and quality filtering.
    """

    def __init__(self, db_pool: asyncpg.Pool, config: WorkerConfig):
        """
        Initialize deep enrichment processor.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        """
        self.db_pool = db_pool
        self.config = config

        # Initialize LLM client for filler detection
        self.openrouter_client = OpenRouterClient(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )

        # Initialize extractors (may be None if not configured)
        self.spotify_extractor = None
        if config.spotify_client_id and config.spotify_client_secret:
            try:
                self.spotify_extractor = SpotifyExtractor(
                    client_id=config.spotify_client_id, client_secret=config.spotify_client_secret
                )
            except Exception as e:
                logger.warning(f"Spotify not available: {e}")

        self.web_search_extractor: Optional[WebSearchExtractor] = None
        try:
            self.web_search_extractor = get_web_search_extractor(
                provider=config.web_search_provider,
                exa_api_key=config.exa_api_key,
            )
        except Exception as e:
            logger.warning(f"Web search not available: {e}")

        # Initialize consolidator for filtering and consolidating enrichment results
        self.consolidator = EnrichmentConsolidator(openrouter_client=self.openrouter_client)

        logger.info("🚀 Deep Enrichment Processor initialized")
        logger.info(f"   Spotify: {'✅' if self.spotify_extractor else '❌'}")
        if self.web_search_extractor:
            logger.info(f"   Web Search: ✅ ({self.web_search_extractor.provider_name})")
        else:
            logger.info("   Web Search: ❌")
        logger.info("   Consolidator: ✅")

    async def process(self, poster_id: str, *, force: bool = False) -> DeepEnrichmentResult:
        """
        Process poster through Stage 3 Deep Enrichment.

        @param poster_id: UUID of poster to process
        @type poster_id: str
        @param force: If True, bypass entity cache and force re-enrichment
        @type force: bool
        @return: DeepEnrichmentResult with processing status
        @rtype: DeepEnrichmentResult
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())
        stage = "deep_enrichment"
        if force:
            logger.info(
                f"📸 Starting deep enrichment (FORCE MODE - bypassing cache) "
                f"for poster_id={poster_id}, run_id={run_id}"
            )
        else:
            logger.info(f"📸 Starting deep enrichment for poster_id={poster_id}, run_id={run_id}")

        try:
            # Step 1: Load vision data and poster metadata
            vision_data = await self._load_vision_data(poster_id)
            if not vision_data:
                return DeepEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error="No vision data found - run Stage 2 first",
                    processing_time=time.time() - start_time,
                )

            poster_metadata = await self._load_poster_metadata(poster_id)
            if not poster_metadata:
                return DeepEnrichmentResult(
                    success=False,
                    poster_id=poster_id,
                    error="Poster not found",
                    processing_time=time.time() - start_time,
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
                await self._update_poster_status(poster_id, "enriched")
                return DeepEnrichmentResult(
                    success=True,
                    poster_id=poster_id,
                    entities_enriched=0,
                    processing_time=time.time() - start_time,
                )

            logger.info(
                f"   Enriching {len(top_entities)} top entities (from {len(entities)} total)"
            )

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

                # Filter filler text using LLM-as-judge
                if not self._is_useful_content(
                    enriched_data,
                    entity_name,
                    entity_type,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                ):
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

            # Step 3b: Enrich event-type entities separately (for description merging, not storage)
            enriched_event_type_entities = []
            if event_type_entities:
                logger.info(
                    f"   Enriching {len(event_type_entities)} event-type entities "
                    f"for description merging"
                )
                for entity in event_type_entities:
                    entity_name = entity["name"]
                    entity_type = entity["entity_type"]

                    logger.info(f"   Processing event-type entity: {entity_name}")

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

                    # Store enriched event-type entity
                    # (for merging, not for storage as regular entity)
                    enriched_event_type_entity = {
                        "name": entity_name,
                        "entity_type": entity_type,
                        "description": enriched_data.get("description", ""),
                    }
                    enriched_event_type_entities.append(enriched_event_type_entity)

            # Step 3c: Consolidate enriched entities using context_document
            logger.info(
                f"   🔄 Step 3c: Consolidating {len(enriched_entities)} "
                f"enriched entities with context_document"
            )
            poster_text = vision_data.get("poster_text", "")
            context_document = vision_data.get("context_document", "")

            logger.info(f"      Context document length: {len(context_document)} chars")
            logger.info(f"      Poster text length: {len(poster_text)} chars")

            # Prepare entities for consolidation (need raw enrichment results)
            # We need to store raw enrichment results during enrichment to pass to consolidation
            entities_for_consolidation = []
            for enriched_entity in enriched_entities:
                # Find original entity to get raw enrichment results
                original_entity = next(
                    (e for e in top_entities if e["name"] == enriched_entity["name"]), None
                )
                if original_entity:
                    # Get raw enrichment data - we need to store this during enrichment
                    # For now, reconstruct from enriched_entity
                    entity_for_consolidation = {
                        "name": enriched_entity["name"],
                        "entity_type": enriched_entity["entity_type"],
                        "confidence": enriched_entity.get("confidence", 0.9),
                        "insights": original_entity.get("insights", ""),
                        "raw_enrichment_results": {
                            "spotify": enriched_entity.get("spotify", {}),
                            # Include both synthesized description AND social_media URLs
                            # The consolidator uses this for web_search_data to generate entity bios
                            "exa": {
                                "description": enriched_entity.get("description", ""),
                                "social_media": enriched_entity.get("social_media", {}),
                            },
                            "google_places": enriched_entity.get("google_places", {}),
                        },
                    }
                    entities_for_consolidation.append(entity_for_consolidation)
                    logger.info(f"      Prepared {enriched_entity['name']} for consolidation")

            if entities_for_consolidation:
                logger.info(
                    f"      Consolidating {len(entities_for_consolidation)} entities "
                    f"with batch consolidation"
                )
                consolidated_entities = self.consolidator.consolidate_and_screen_batch(
                    entities=entities_for_consolidation,
                    vision_context=vision_context,
                    events=events,
                    poster_text=poster_text,
                    context_document=context_document,
                )
                logger.info(
                    f"      ✅ Consolidation complete: {len(consolidated_entities)} entities passed"
                )

                # Build set of entity names that passed screening for efficient lookup
                passed_entity_names = {
                    consolidated.get("name") for consolidated in consolidated_entities
                }

                # Update enriched_entities with consolidated descriptions
                for consolidated in consolidated_entities:
                    # Find matching enriched entity
                    for i, enriched in enumerate(enriched_entities):
                        if enriched["name"] == consolidated.get("name"):
                            # Update description from consolidation (event-agnostic bio)
                            if consolidated.get("consolidated_description"):
                                enriched_entities[i]["description"] = consolidated[
                                    "consolidated_description"
                                ]
                                logger.info(
                                    f"      📝 Updated description for {enriched['name']}: "
                                    f"{consolidated['consolidated_description'][:100]}..."
                                )

                            # Update event_role from consolidation (event-specific role)
                            if consolidated.get("event_role"):
                                enriched_entities[i]["event_role"] = consolidated["event_role"]
                                logger.info(
                                    f"      🎭 Updated event_role for {enriched['name']}: "
                                    f"{consolidated['event_role']}"
                                )
                            elif "event_role" in consolidated:
                                # Explicitly set to None if consolidation returned
                                # null/empty event_role
                                enriched_entities[i]["event_role"] = None
                            # Update filtered data (only if consolidation returned
                            # meaningful data)
                            if consolidated.get("filtered_data"):
                                filtered = consolidated["filtered_data"]
                                # Only update Spotify if consolidation returned
                                # valid data with a URL
                                # Consolidation may set spotify to null/empty if
                                # name doesn't match - preserve original in that case
                                spotify_from_consolidation = filtered.get("spotify")
                                if spotify_from_consolidation and isinstance(
                                    spotify_from_consolidation, dict
                                ):
                                    # Check if consolidation returned meaningful
                                    # Spotify data (has url or uri field)
                                    if spotify_from_consolidation.get(
                                        "url"
                                    ) or spotify_from_consolidation.get("uri"):
                                        # Preserve web URL format - if consolidation
                                        # returned URI in url field, fix it
                                        original_spotify = enriched.get("spotify", {})
                                        consolidated_spotify = spotify_from_consolidation.copy()

                                        # Ensure URL is web format, not URI format
                                        url = consolidated_spotify.get("url", "")
                                        if url and url.startswith("spotify:"):
                                            # Consolidation returned URI in url field -
                                            # extract artist ID and convert to web URL
                                            if ":" in url:
                                                artist_id = url.split(":")[-1]
                                                consolidated_spotify["url"] = (
                                                    f"https://open.spotify.com/artist/{artist_id}"
                                                )
                                                logger.debug(
                                                    f"      🔧 Fixed Spotify URL format for {enriched['name']} (URI → web URL)"
                                                )
                                            else:
                                                # Fallback: use original web URL if available
                                                original_url = original_spotify.get("url")
                                                if (
                                                    original_url
                                                    and isinstance(original_url, str)
                                                    and original_url.startswith("https://")
                                                ):
                                                    consolidated_spotify["url"] = original_url

                                        # Preserve URI field if original had it
                                        original_uri = original_spotify.get("uri")
                                        if original_uri and not consolidated_spotify.get("uri"):
                                            consolidated_spotify["uri"] = original_uri

                                        # Preserve top_tracks and albums from original if consolidation didn't include them or returned empty
                                        # Check if consolidation has meaningful top_tracks (non-empty list)
                                        consolidated_tracks = consolidated_spotify.get(
                                            "top_tracks", []
                                        )
                                        original_tracks = original_spotify.get("top_tracks", [])
                                        if (
                                            (
                                                not consolidated_tracks
                                                or (
                                                    isinstance(consolidated_tracks, list)
                                                    and len(consolidated_tracks) == 0
                                                )
                                            )
                                            and original_tracks
                                            and isinstance(original_tracks, list)
                                            and len(original_tracks) > 0
                                        ):
                                            consolidated_spotify["top_tracks"] = original_tracks
                                            logger.debug(
                                                f"      🔧 Preserved top_tracks for {enriched['name']} ({len(original_tracks)} tracks)"
                                            )

                                        consolidated_albums = consolidated_spotify.get("albums", [])
                                        original_albums = original_spotify.get("albums", [])
                                        if (
                                            (
                                                not consolidated_albums
                                                or (
                                                    isinstance(consolidated_albums, list)
                                                    and len(consolidated_albums) == 0
                                                )
                                            )
                                            and original_albums
                                            and isinstance(original_albums, list)
                                            and len(original_albums) > 0
                                        ):
                                            consolidated_spotify["albums"] = original_albums
                                            logger.debug(
                                                f"      🔧 Preserved albums for {enriched['name']} ({len(original_albums)} albums)"
                                            )

                                        # Preserve other fields that might be missing
                                        for key in ["name", "followers", "popularity"]:
                                            if (
                                                key not in consolidated_spotify
                                                and key in original_spotify
                                            ):
                                                consolidated_spotify[key] = original_spotify[key]

                                        enriched_entities[i]["spotify"] = consolidated_spotify
                                        logger.info(
                                            f"      🎵 Updated Spotify data for {enriched['name']}"
                                        )
                                    else:
                                        # Consolidation returned empty Spotify dict - preserve original
                                        logger.debug(
                                            f"      ⚠️  Consolidation returned empty Spotify for {enriched['name']}, preserving original"
                                        )
                                # If consolidation didn't include spotify at all, preserve original (don't overwrite)
                                if filtered.get("social_media"):
                                    enriched_entities[i]["social_media"] = filtered["social_media"]
                            break

                # Filter enriched_entities to only include entities that passed screening
                # This ensures entities that failed consolidation (wrong domain, wrong Spotify match, etc.) are not stored
                original_count = len(enriched_entities)
                enriched_entities = [
                    enriched
                    for enriched in enriched_entities
                    if enriched["name"] in passed_entity_names
                ]
                filtered_count = original_count - len(enriched_entities)
                if filtered_count > 0:
                    logger.info(
                        f"      🚫 Filtered out {filtered_count} entities that failed screening (wrong domain, wrong Spotify match, etc.)"
                    )
            else:
                logger.warning("      ⚠️  No entities prepared for consolidation")

            # Step 4: Store enriched entities to database (only entities that passed screening)
            await self._store_enriched_entities(poster_id, enriched_entities)

            # Step 4b: Merge event-type entity descriptions into events, then store
            events_to_store = vision_data.get("events", [])
            if enriched_event_type_entities:
                events_to_store = self._merge_event_descriptions(
                    events_to_store, enriched_event_type_entities
                )
            await self._store_events_from_vision(poster_id, events_to_store)

            # Step 5: Update poster status
            await self._update_poster_status(poster_id, "enriched")

            # Step 6: Flush cost metrics to database
            logger.info("💰 Step 6: Flushing cost metrics to database...")
            try:
                cost_tracker = get_global_cost_tracker()
                async with self.db_pool.acquire() as conn:
                    await cost_tracker.flush_to_db(poster_id, run_id, stage, conn)
                logger.info("✅ Cost metrics flushed to database")
            except Exception as e:
                # SAFE TO CONTINUE: Cost tracking failure shouldn't block enrichment
                logger.error(f"⚠️  Failed to flush cost metrics: {e}", exc_info=True)

            processing_time = time.time() - start_time
            logger.info(
                f"✅ Deep enrichment complete: {len(enriched_entities)} entities, {cache_hits} cache hits, {cache_misses} misses ({processing_time:.2f}s)"
            )

            return DeepEnrichmentResult(
                success=True,
                poster_id=poster_id,
                entities_enriched=len(enriched_entities),
                cache_hits=cache_hits,
                cache_misses=cache_misses,
                processing_time=processing_time,
            )

        except Exception as e:
            logger.error(f"❌ Deep enrichment failed: {e}", exc_info=True)
            return DeepEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error=str(e),
                processing_time=time.time() - start_time,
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
            title_lower = event_title.lower().strip()
            filtered_entities = [
                e
                for e in non_venue_entities
                if not self._is_title_match(e.get("name", ""), title_lower)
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

    def _is_title_match(self, entity_name: str, event_title: str) -> bool:
        """
        Check if entity name is essentially the event title (low enrichment value).

        @param entity_name: Entity name to check
        @type entity_name: str
        @param event_title: Event title to match against
        @type event_title: str
        @return: True if entity matches title (should be filtered)
        @rtype: bool
        """
        name_lower = entity_name.lower().strip()
        title_lower = event_title.lower().strip()

        # Exact match
        if name_lower == title_lower:
            return True

        # Substring match (>80% overlap)
        if len(name_lower) > MIN_NAME_LENGTH_FOR_SUBSTRING and (
            name_lower in title_lower or title_lower in name_lower
        ):
            overlap_ratio = min(len(name_lower), len(title_lower)) / max(
                len(name_lower), len(title_lower)
            )
            if overlap_ratio > NAME_OVERLAP_THRESHOLD:
                return True

        return False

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

        # Check cache first (unless force mode)
        if not force:
            cached = await self._check_entity_cache(normalized_name, entity_type, region)
            if cached and self._is_fresh(cached["last_enriched_at"], max_age_days=30):
                await self._increment_cache_hit(cached["id"])
                # Parse JSONB data if it's a string (asyncpg returns JSONB as dict or str)
                cached_data = cached["data"]
                if isinstance(cached_data, str):
                    cached_data = json.loads(cached_data)
                enriched_data = cached_data.copy() if isinstance(cached_data, dict) else cached_data
                enriched_data["from_cache"] = True
                return enriched_data

        # Cache miss (or force mode) - enrich via providers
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

        # Store to cache
        await self._store_entity_cache(normalized_name, entity_type, region, enriched_data)

        return enriched_data

    async def _check_entity_cache(
        self, normalized_name: str, entity_type: str, region: str
    ) -> Optional[dict[str, Any]]:
        """
        Check entity cache for existing enrichment data.

        @param normalized_name: Normalized entity name
        @type normalized_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param region: Region code
        @type region: str
        @return: Cached data dict or None
        @rtype: Optional[Dict[str, Any]]
        """
        query = """
            SELECT id, data, last_enriched_at, hit_count
            FROM entity_cache
            WHERE normalized_name = $1 AND entity_type = $2 AND region = $3
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, normalized_name, entity_type, region)

        if not row:
            return None

        return {
            "id": str(row["id"]),
            "data": row["data"],
            "last_enriched_at": row["last_enriched_at"],
            "hit_count": row["hit_count"],
        }

    async def _increment_cache_hit(self, cache_id: str) -> None:
        """
        Increment cache hit counter.

        @param cache_id: Cache entry UUID
        @type cache_id: str
        """
        query = """
            UPDATE entity_cache
            SET hit_count = hit_count + 1
            WHERE id = $1
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, cache_id)

    def _is_fresh(self, last_enriched_at: datetime, max_age_days: int = 30) -> bool:
        """
        Check if cache entry is fresh.

        @param last_enriched_at: Timestamp of last enrichment
        @type last_enriched_at: datetime
        @param max_age_days: Maximum age in days
        @type max_age_days: int
        @return: True if fresh
        @rtype: bool
        """
        age = datetime.now(last_enriched_at.tzinfo) - last_enriched_at
        # Use total_seconds() to get fractional days, not just age.days (which truncates)
        age_days = age.total_seconds() / 86400.0
        return age_days < max_age_days

    async def _store_entity_cache(
        self, normalized_name: str, entity_type: str, region: str, data: dict[str, Any]
    ) -> None:
        """
        Store enriched entity data to cache (upsert).

        @param normalized_name: Normalized entity name
        @type normalized_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param region: Region code
        @type region: str
        @param data: Enriched entity data
        @type data: Dict[str, Any]
        """
        query = """
            INSERT INTO entity_cache (
                normalized_name, entity_type, region, data, enrichment_version
            )
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (normalized_name, entity_type, region)
            DO UPDATE SET
                data = EXCLUDED.data,
                last_enriched_at = NOW(),
                enrichment_version = EXCLUDED.enrichment_version
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(
                query, normalized_name, entity_type, region, json.dumps(data), "v3_deep_enrichment"
            )

    async def _run_enrichment_providers(
        self,
        entity: dict[str, Any],
        region: str,  # noqa: ARG002
        location_hint: Optional[str] = None,
        user_provided_urls: Optional[list[str]] = None,  # noqa: ARG002
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        search_context: str = "",
    ) -> dict[str, Any]:
        """
        Run enrichment providers (Spotify + Google CSE).

        @param entity: Entity to enrich
        @type entity: Dict[str, Any]
        @param region: Region code for geolocation
        @type region: str
        @return: Enriched data dict
        @rtype: Dict[str, Any]
        """
        entity_name = entity["name"]
        entity_type = entity["entity_type"]
        search_query = entity.get("search_query", entity_name)

        enriched = {"description": "", "spotify": {}, "social_media": {}, "google_places": {}}

        # Spotify for musical entities
        normalized_type = EntityType.normalize(entity_type)
        if normalized_type.is_musical and self.spotify_extractor:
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

        # Web search for all entities (with geolocation)
        # Note: User-provided URLs are scraped in pre-enrichment and their content
        # informs the search_context from vision analysis. We don't use includeDomains
        # because: (1) it restricts Exa to ONLY those domains, missing other sources,
        # and (2) URL string matching is unreliable (e.g., worldofjazz.nl/399136 doesn't
        # contain "Joost Kesselaar" even though the page is about him).
        if self.web_search_extractor:
            try:
                search_results = self.web_search_extractor.search_with_ai_synthesis(
                    query=search_query,
                    entity_name=entity_name,
                    entity_type=entity_type,
                    num_results=10,
                    location_hint=location_hint,  # Pass location_hint for gl parameter extraction
                    search_context=search_context,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

                # Extract description and social media from search results
                entity_data = search_results.entity
                enriched["description"] = entity_data.get("description", "")
                enriched["social_media"] = entity_data.get("social_media", {})

                raw_items = (
                    search_results.raw_search_results.get("items", [])
                    if isinstance(search_results.raw_search_results, dict)
                    else []
                )
                logger.info(
                    f"     🔍 Web Search ({search_results.provider}): {len(raw_items)} results"
                )
            except Exception as e:
                logger.warning(f"     ⚠️  Web search failed: {e}")

        # Note: We don't try to match user-provided URLs to entities here because
        # URL string matching is unreliable (e.g., worldofjazz.nl/399136 is about
        # "Joost Kesselaar" but the URL doesn't contain his name). The scraped content
        # from these URLs is already in the context_document and informs search_context.
        # Exa's semantic search + AI synthesis will find and attribute relevant info.

        return enriched

    def _is_useful_content(
        self,
        enriched_data: dict[str, Any],
        entity_name: str,
        entity_type: str,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> bool:
        """
        Check if enriched content is useful (not filler) using LLM-as-judge.

        Uses structural heuristics first, then LLM evaluation if needed.

        @param enriched_data: Enriched entity data
        @type enriched_data: Dict[str, Any]
        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @return: True if content is useful
        @rtype: bool
        """
        # Structural heuristics: must have at least one useful data point
        has_spotify = bool(enriched_data.get("spotify", {}).get("url"))
        has_social = bool(enriched_data.get("social_media", {}).get("website"))
        description = enriched_data.get("description", "").strip()
        has_description = len(description) > MIN_CONTEXT_DOCUMENT_LENGTH

        # If has concrete data (Spotify, social media), it's useful
        if has_spotify or has_social:
            return True

        # If no description, not useful
        if not has_description:
            return False

        # Use LLM-as-judge to evaluate description quality
        try:
            prompt = f"""Evaluate if this entity description is useful or just filler text.

Entity: {entity_name} ({entity_type})
Description: {description[:500]}

A useful description contains:
- Specific facts (dates, locations, genres, notable work)
- Concrete information about who/what the entity is
- Actionable details (where to find them, what they do)
- External validation (awards, media mentions, follower counts)

Filler/Low-value descriptions include:
- Vague statements ("might be", "appears to be", "could not be found")
- Meta-commentary about the search process
- Generic placeholders ("no specific information", "unable to determine")
- Descriptions that just restate the entity name
- Information that would be obvious from the event poster itself

CRITICAL: If the description just describes what "{entity_name}" literally means
(e.g., "Taalcafe is a language cafe event") without external context, it's FILLER.

Respond with ONLY "USEFUL" or "FILLER"."""

            response = self.openrouter_client.generate_text(
                query=prompt,
                temperature=0.0,
                max_tokens=10,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            is_useful = response.strip().upper().startswith("USEFUL")
            return is_useful

        except Exception as e:
            logger.warning(f"LLM filler detection failed: {e}, defaulting to structural check")
            # Fallback: if description exists and is long enough, assume useful
            return has_description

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

    async def _store_events_from_vision(self, poster_id: str, events: list[dict[str, Any]]) -> None:
        """
        Store extracted events from vision_analysis to events table.

        Events are extracted in Stage 2 (pre-enrichment) and stored as JSONB
        in vision_analysis.extracted_events. This method persists them to the
        events table for frontend queries.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param events: List of event dicts from vision analysis
        @type events: List[Dict[str, Any]]
        """
        if not events:
            logger.warning(f"No events to store for poster_id={poster_id}")
            return

        async with self.db_pool.acquire() as conn, conn.transaction():
            # Preserve existing series_id and series_name before deleting
            existing_series = await conn.fetchrow(
                """
                    SELECT series_id, series_name, is_series_instance
                    FROM events
                    WHERE poster_id = $1
                    LIMIT 1
                """,
                poster_id,
            )

            # Delete existing events for this poster (idempotency)
            await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)

            # Insert new events
            for event in events:
                # Map vision prompt key 'datetime' to database column 'event_datetime'
                # Check both keys to handle data from vision analysis (datetime) or database (event_datetime)
                event_datetime = event.get("datetime") or event.get("event_datetime")
                if event_datetime:
                    if isinstance(event_datetime, str):
                        from dateutil import parser as dateutil_parser

                        try:
                            event_datetime = dateutil_parser.isoparse(event_datetime)
                        except (ValueError, TypeError) as e:
                            # SAFE TO CONTINUE: Invalid datetime string is set to None.
                            # The event can still be stored without a datetime - other fields (title, description, etc.)
                            # are sufficient for the frontend to display the event.
                            logger.warning(
                                f"Failed to parse event_datetime: {event_datetime}, error: {e}"
                            )
                            event_datetime = None
                    # If already a datetime object, use it directly
                    elif hasattr(event_datetime, "isoformat"):
                        pass  # Already a datetime object
                    else:
                        logger.warning(f"event_datetime is unexpected type: {type(event_datetime)}")
                        event_datetime = None

                    # Normalize to next occurrence - find the next time this month+day occurs
                    # This handles LLM year inference errors cleanly
                    if event_datetime:
                        event_datetime = normalize_event_date_to_next_occurrence(event_datetime)
                else:
                    event_datetime = None

                # Map vision prompt key 'datetimes' to database column 'event_datetimes'
                # Check both keys to handle data from vision analysis (datetimes) or database (event_datetimes)
                event_datetimes = event.get("datetimes", []) or event.get("event_datetimes", [])
                parsed_datetimes = []
                if event_datetimes:
                    from dateutil import parser as dateutil_parser

                    for dt_str in event_datetimes:
                        try:
                            if isinstance(dt_str, str):
                                dt = dateutil_parser.isoparse(dt_str)
                            else:
                                dt = dt_str

                            # Normalize to next occurrence - find the next time this month+day occurs
                            dt = normalize_event_date_to_next_occurrence(dt)
                            parsed_datetimes.append(dt)
                        except (ValueError, TypeError) as e:
                            # SAFE TO CONTINUE: Invalid datetime strings in array are skipped.
                            # We continue processing other valid datetimes rather than failing the entire event.
                            logger.warning(
                                f"Failed to parse event_datetime in array: {dt_str}, error: {e}"
                            )
                            continue

                # If we have a single event_datetime but no parsed_datetimes, add it
                if event_datetime and not parsed_datetimes:
                    parsed_datetimes = [event_datetime]

                # CRITICAL: Sort dates chronologically before storing
                # This ensures dates are always in correct order regardless of LLM output order
                if parsed_datetimes:
                    parsed_datetimes = sorted(parsed_datetimes)

                # Determine if this is a multi-day event
                is_multi_day = len(parsed_datetimes) > 1

                # Cap at 5 dates to prevent spam
                datetimes_to_store = parsed_datetimes[:5] if parsed_datetimes else []

                # Handle pricing - ensure it's a dict
                pricing = event.get("pricing", {})
                if isinstance(pricing, str):
                    # If pricing is a string, wrap it in details field
                    pricing = {"details": pricing}
                elif isinstance(pricing, list):
                    # If pricing is an array, try to parse it
                    prices = []
                    for price_str in pricing:
                        if isinstance(price_str, str):
                            match = re.search(r"([€$£]?)\s*(\d+\.?\d*)", price_str)
                            if match:
                                prices.append(float(match.group(2)))
                    if prices:
                        currency_map = {"€": "EUR", "$": "USD", "£": "GBP"}
                        currency_symbol = re.search(r"([€$£])", pricing[0] if pricing else "€")
                        currency = currency_map.get(
                            currency_symbol.group(1) if currency_symbol else "€", "EUR"
                        )
                        if len(prices) == 1:
                            pricing = {
                                "amount": prices[0],
                                "currency": currency,
                                "details": " | ".join(pricing),
                            }
                        else:
                            pricing = {
                                "min": min(prices),
                                "max": max(prices),
                                "currency": currency,
                                "details": " | ".join(pricing),
                            }
                    else:
                        pricing = {"details": " | ".join(str(p) for p in pricing)}
                elif not isinstance(pricing, dict):
                    pricing = {}

                # Prepare common event data
                title = event.get("title", "Untitled Event")
                description = event.get("description", "")
                schedule = event.get("schedule", [])
                location = event.get("location", "")
                performers = event.get("performers", [])
                is_recurring = event.get("is_recurring", False)
                recurrence_pattern = event.get("recurrence_pattern", None)
                # Preserve series fields from existing event if available, otherwise use vision data
                if existing_series and existing_series["series_id"]:
                    is_series = existing_series["is_series_instance"]
                    series_name = existing_series["series_name"]
                    series_id = existing_series["series_id"]
                else:
                    is_series = event.get("is_series", False)
                    series_name = event.get("series_name", None)
                    series_id = None

                if is_multi_day and datetimes_to_store:
                    # Create one event record per date (max 5)
                    for dt in datetimes_to_store:
                        # Create schedule string for this specific date
                        schedule_for_date = [dt.strftime("%A, %d %B %Y")]

                        await conn.execute(
                            """
                                INSERT INTO events (
                                    poster_id, title, description, schedule,
                                    event_datetime, event_datetimes,
                                    location, performers, pricing,
                                    is_recurring, recurrence_pattern, is_multi_day,
                                    is_series_instance, series_name, series_id
                                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
                            """,
                            poster_id,
                            title,
                            description,
                            schedule_for_date,
                            dt,  # Individual date for this event record
                            [
                                dt
                            ],  # Store only this record's date (not full list) to avoid redundancy
                            location,
                            performers,
                            json.dumps(pricing),
                            is_recurring,
                            recurrence_pattern,
                            True,  # noqa: FBT003 - SQL parameter must be positional
                            is_series,
                            series_name,
                            series_id,
                        )
                else:
                    # Single date - use existing logic
                    # Use event_datetime if available, otherwise use first from parsed_datetimes
                    single_datetime = (
                        event_datetime
                        if event_datetime
                        else (datetimes_to_store[0] if datetimes_to_store else None)
                    )

                    await conn.execute(
                        """
                            INSERT INTO events (
                                poster_id, title, description, schedule,
                                event_datetime, event_datetimes,
                                location, performers, pricing,
                                is_recurring, recurrence_pattern, is_multi_day,
                                is_series_instance, series_name, series_id
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
                        """,
                        poster_id,
                        title,
                        description,
                        schedule,
                        single_datetime,
                        parsed_datetimes if parsed_datetimes else None,
                        location,
                        performers,
                        json.dumps(pricing),
                        is_recurring,
                        recurrence_pattern,
                        False,  # noqa: FBT003 - SQL parameter must be positional
                        is_series,
                        series_name,
                        series_id,
                    )

        # Count total event records created (may be more than len(events) if multi-day)
        async with self.db_pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM events WHERE poster_id = $1", poster_id
            )
        logger.info(
            f"💾 Stored {count} event record(s) for poster_id={poster_id} (from {len(events)} extracted event(s))"
        )

    async def _update_poster_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value
        @type status: str
        """
        query = """
            UPDATE posters
            SET status = $1, updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, status, poster_id)

        logger.info(f"✅ Poster status updated to: {status}")
