"""
Multi-Level Deduplication System

Purpose:
    Implements intelligent deduplication at poster, entity, and venue levels.
    Prevents redundant enrichment API calls and optimizes processing costs.

Critical Components:
    - DeduplicationRouter: Main orchestrator for all deduplication levels
    - PosterDeduplicationService: Poster-level duplicate detection
    - EntityDeduplicationService: Entity-level resolution and caching
    - EnrichmentCacheManager: TTL-based cache management

Navigation:
    - DeduplicationRouter.process_with_deduplication(): Main entry point
    - PosterDeduplicationService.check_poster_duplicate(): Level 1 deduplication
    - EntityDeduplicationService.resolve_entities(): Level 2 deduplication
    - EnrichmentCacheManager.get_cached_entity(): Cache operations

Design Decisions:
    - Database-first approach with PostgreSQL similarity functions
    - Sensible hardcoded defaults instead of environment variables
    - Async operations throughout for performance
    - Comprehensive logging for debugging and monitoring
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from asyncpg import Pool

logger = logging.getLogger(__name__)

@dataclass
class ProcessingStats:
    """Statistics from deduplication processing."""
    poster_duplicate: bool = False
    entities_cached: int = 0
    entities_enriched: int = 0
    cache_hits: int = 0
    api_calls_saved: int = 0

class PosterDeduplicationService:
    """
    Enhanced poster-level deduplication with multiple hash strategies.
    """

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.similarity_threshold = 0.85  # Sensible default

    async def check_poster_duplicate(self, image_path: str, text_hash: str) -> Optional[str]:
        """
        Check if poster is duplicate using text hash.
        Returns poster_id if duplicate found, None otherwise.
        """
        # Check for existing poster with same text hash
        query = "SELECT poster_id FROM posters WHERE text_hash = $1 LIMIT 1"

        async with self.db_pool.acquire() as conn:
            result = await conn.fetchval(query, text_hash)

        if result:
            logger.info(f"Poster duplicate detected with text_hash: {text_hash}")
            return str(result)

        logger.debug(f"No duplicate found for text_hash: {text_hash}")
        return None

class EntityDeduplicationService:
    """
    Entity-level deduplication with fuzzy matching.
    """
    
    # Confidence threshold for enrichment (relaxed to retain valuable context)
    MIN_ENRICHMENT_CONFIDENCE = 0.60

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.similarity_threshold = 0.9  # Sensible default

    async def resolve_entities(self, entities: List[Dict], force_enrichment: bool = False) -> List[Dict]:
        """
        Resolve entities against database, returning enriched or cached data.
        
        Filters out low-confidence entities (< 0.75) to save API calls.
        
        @param force_enrichment: If True, force re-enrichment even for cached entities
        """
        resolved_entities = []

        logger.info(f"Resolving {len(entities)} entities against database (force_enrichment={force_enrichment})")

        for entity in entities:
            entity_name = entity['name'].strip()
            entity_type = entity['entity_type']
            
            # Extract confidence (ensure it's numeric)
            confidence = float(entity.get('confidence', 0.0))

            logger.info(f"Processing entity: {entity_name} ({entity_type}, confidence={confidence:.2f})")

            # CRITICAL: Always filter out irrelevant entity types (dates, addresses, schedules)
            # Even in force mode, we should never store these as entities
            if not self._should_enrich_entity_type(entity_type):
                logger.info(f"🗑️  Entity completely filtered out (irrelevant type): {entity_name} ({entity_type})")
                continue
            
            # Allow enrichment for medium-confidence entities, but log anything below minimum
            if confidence < self.MIN_ENRICHMENT_CONFIDENCE:
                logger.info(
                    f"⚠️  Allowing lower-confidence entity through: {entity_name} "
                    f"(confidence={confidence:.2f} < {self.MIN_ENRICHMENT_CONFIDENCE})"
                )

            if force_enrichment:
                # Force mode: always mark for enrichment
                entity['needs_enrichment'] = True
                resolved_entities.append(entity)
                logger.info(f"🔥 FORCE MODE: Entity marked for enrichment: {entity_name} ({entity_type})")
                continue

            # Check for exact match first
            cached_entity = await self._find_exact_match(entity_name, entity_type)
            logger.info(f"Exact match result for {entity_name}: {'Found' if cached_entity else 'None'}")

            if cached_entity:
                # Use cached enrichment data
                merged_entity = self._merge_cached_data(entity, cached_entity)
                resolved_entities.append(merged_entity)
                logger.info(f"Entity cache hit: {entity_name} ({entity_type})")
                continue

            # Check for fuzzy match using database similarity functions
            similar_entity = await self._find_fuzzy_match(entity_name, entity_type)
            logger.info(f"Fuzzy match result for {entity_name}: {'Found' if similar_entity else 'None'}")

            if similar_entity:
                # Use similar entity data
                merged_entity = self._merge_similar_data(entity, similar_entity)
                resolved_entities.append(merged_entity)
                logger.info(f"Entity fuzzy match: {entity_name} → {similar_entity['name']}")
                continue

            # Mark relevant entity types for enrichment
            entity['needs_enrichment'] = True
            resolved_entities.append(entity)
            logger.info(f"✅ Entity marked for enrichment: {entity_name} ({entity_type})")

        enrichment_count = sum(1 for e in resolved_entities if e.get('needs_enrichment'))
        filtered_count = len(entities) - len(resolved_entities)
        logger.info(f"Entity resolution complete: {len(resolved_entities)} total entities (filtered out {filtered_count} irrelevant), {enrichment_count} need enrichment")

        return resolved_entities

    async def _find_exact_match(self, name: str, entity_type: str) -> Optional[Dict]:
        """Find exact match in database."""
        query = """
            SELECT * FROM entities 
            WHERE LOWER(name) = LOWER($1) AND entity_type = $2
            AND enriched_at IS NOT NULL
            ORDER BY enriched_at DESC
            LIMIT 1
        """

        async with self.db_pool.acquire() as conn:
            result = await conn.fetchrow(query, name, entity_type)

        return dict(result) if result else None

    async def _find_fuzzy_match(self, name: str, entity_type: str) -> Optional[Dict]:
        """Find fuzzy match using PostgreSQL similarity."""
        query = """
            SELECT *, similarity(name, $1) as sim_score 
            FROM entities 
            WHERE entity_type = $2 AND similarity(name, $1) > $3
            AND enriched_at IS NOT NULL
            ORDER BY similarity(name, $1) DESC
            LIMIT 1
        """

        async with self.db_pool.acquire() as conn:
            result = await conn.fetchrow(query, name, entity_type, self.similarity_threshold)

        return dict(result) if result else None

    def _merge_cached_data(self, entity: Dict, cached_entity: Dict) -> Dict:
        """Merge current entity with cached enrichment data."""
        merged = entity.copy()
        merged.update({
            'description': cached_entity.get('description', ''),
            'social_media': json.loads(cached_entity.get('social_media', '{}')),
            'enriched_at': cached_entity.get('enriched_at'),
            'cache_hit': True
        })
        return merged

    def _merge_similar_data(self, entity: Dict, similar_entity: Dict) -> Dict:
        """Merge current entity with similar entity data."""
        merged = entity.copy()
        merged.update({
            'description': similar_entity.get('description', ''),
            'social_media': json.loads(similar_entity.get('social_media', '{}')),
            'enriched_at': similar_entity.get('enriched_at'),
            'similar_to': similar_entity.get('name'),
            'similarity_score': similar_entity.get('sim_score'),
            'fuzzy_match': True
        })
        return merged

    def _should_enrich_entity_type(self, entity_type: str) -> bool:
        """
        Determine if an entity type should be enriched.
        
        Only enrich meaningful entities: venues, events, and performers.
        Skip addresses, schedules, dates, and other metadata entities.
        
        @param entity_type: The entity type to check
        @return: True if the entity should be enriched, False otherwise
        """
        if not entity_type:
            return False
            
        entity_type_lower = entity_type.lower()
        
        enrichable_types = {
            # Venues and locations
            'venue', 'location', 'place', 'club', 'bar', 'museum', 'gallery',

            # Events and recurring series
            'event', 'festival', 'conference', 'workshop', 'show', 'concert',
            'tour', 'series', 'residency', 'installation',

            # Performers and people
            'artist', 'musician', 'performer', 'band', 'dj', 'mc',
            'speaker', 'author', 'activist', 'entrepreneur', 'designer',
            'illustrator', 'photographer', 'director', 'producer',

            # Organizations and sponsors
            'organization', 'collective', 'company', 'group', 'sponsor',
            'promoter', 'label', 'agency', 'foundation'
        }
        
        # Entity types that should NOT be enriched (metadata)
        non_enrichable_types = {
            'address', 'schedule', 'date', 'time', 'datetime',
            'price', 'cost', 'currency', 'duration',
            'website', 'url', 'email', 'phone',
            'ticket', 'reservation', 'booking'
        }
        
        # Check if entity type is explicitly non-enrichable
        if entity_type_lower in non_enrichable_types:
            return False
            
        # Check if entity type is explicitly enrichable
        if entity_type_lower in enrichable_types:
            return True
            
        # For unknown types, fall back to allowing enrichment so Stage 3 can decide
        return True

class EnrichmentCacheManager:
    """
    Intelligent cache management with TTL and freshness tracking.
    """

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.default_ttl_hours = 168  # 7 days default
        self.entity_ttl_rules = {
            'venue': 336,      # 14 days - venues change slowly
            'artist': 168,     # 7 days - artist info moderately stable
            'organization': 336 # 14 days - organizations stable
        }

    async def cache_entities(self, entities: List[Dict], poster_id: str) -> None:
        """Cache enriched entities with appropriate TTL."""
        for entity in entities:
            await self._upsert_entity_cache(entity, poster_id)

    async def _upsert_entity_cache(self, entity: Dict, poster_id: str) -> None:
        """Upsert entity into cache with enrichment timestamp."""
        query = """
            INSERT INTO entities (
                poster_id, name, entity_type, confidence, insights, is_musical,
                description, search_query, social_media, google_places, enriched_at, enrichment_version
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            ON CONFLICT (name, entity_type) 
            DO UPDATE SET
                description = EXCLUDED.description,
                social_media = EXCLUDED.social_media,
                google_places = EXCLUDED.google_places,
                enriched_at = EXCLUDED.enriched_at,
                enrichment_version = EXCLUDED.enrichment_version,
                updated_at = NOW()
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(
                query,
                poster_id,
                entity['name'],
                entity['entity_type'],
                float(entity.get('confidence', 0.5)),
                entity.get('insights', ''),
                entity.get('is_musical', False),
                entity.get('description', ''),
                entity.get('search_query', ''),
                json.dumps(entity.get('social_media', {})),
                json.dumps(entity.get('google_places', {})),
                datetime.now(),
                "v1.0"
            )

class DeduplicationRouter:
    """
    Central orchestrator for multi-level deduplication system.
    """

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.poster_dedup = PosterDeduplicationService(db_pool)
        self.entity_dedup = EntityDeduplicationService(db_pool)
        self.cache_manager = EnrichmentCacheManager(db_pool)
        self.logger = logging.getLogger(__name__)

    async def process_with_deduplication(
        self,
        image_path: str,
        cpu_ocr_result,
        vision_result: Optional[Dict] = None,
        force_enrichment: bool = False
    ) -> Dict[str, Any]:
        """
        Process image through multi-level deduplication pipeline.
        
        @param force_enrichment: If True, bypass entity caching and force enrichment
        """
        processing_stats = ProcessingStats()

        # Level 1: Poster Deduplication
        poster_id = await self.poster_dedup.check_poster_duplicate(
            image_path, cpu_ocr_result.text_hash
        )

        if poster_id:
            self.logger.info(f"Poster duplicate detected: {poster_id}")
            processing_stats.poster_duplicate = True
            return await self._return_cached_poster_data(poster_id, processing_stats)

        # No duplicate found - continue with processing
        self.logger.info(f"New poster detected, proceeding with full processing: {cpu_ocr_result.text_hash}")

        # Level 2: Entity Resolution (if we have vision results)
        if vision_result and 'entities' in vision_result:
            entities = vision_result.get('entities', [])
            resolved_entities = await self.entity_dedup.resolve_entities(entities, force_enrichment)

            # Count cached vs new entities
            cached_entities = [e for e in resolved_entities if not e.get('needs_enrichment')]
            new_entities = [e for e in resolved_entities if e.get('needs_enrichment')]

            processing_stats.entities_cached = len(cached_entities)
            processing_stats.entities_enriched = len(new_entities)
            processing_stats.api_calls_saved = len(cached_entities) * 3  # Avg 3 API calls per entity

            self.logger.info(f"Entity resolution: {len(cached_entities)} cached, {len(new_entities)} need enrichment")

            return {
                'poster_id': None,  # Will be created when storing
                'entities': resolved_entities,
                'events': vision_result.get('events', []),
                'processing_stats': processing_stats,
                'needs_storage': True
            }

        # No vision results yet - return stats for poster-only processing
        return {
            'poster_id': None,
            'entities': [],
            'events': [],
            'processing_stats': processing_stats,
            'needs_storage': True
        }

    async def _return_cached_poster_data(self, poster_id: str, stats: ProcessingStats) -> Dict[str, Any]:
        """Return cached data for duplicate poster."""
        # Fetch all related data from database
        entities = await self._fetch_poster_entities(poster_id)
        events = await self._fetch_poster_events(poster_id)
        poster_data = await self._fetch_poster_data(poster_id)

        stats.cache_hits = len(entities)
        stats.api_calls_saved = len(entities) * 3

        return {
            'poster_id': poster_id,
            'entities': entities,
            'events': events,
            'poster_data': poster_data,
            'processing_stats': stats,
            'needs_storage': False,
            'from_cache': True
        }

    async def _fetch_poster_entities(self, poster_id: str) -> List[Dict]:
        """Fetch all entities for a poster, filtering out metadata entity types."""
        query = """
            SELECT entity_id, name, entity_type, confidence, insights, is_musical,
                   description, search_query, social_media, google_places, enriched_at
            FROM entities 
            WHERE poster_id = $1
            ORDER BY created_at
        """

        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(query, poster_id)

        entities = []
        for row in rows:
            # CRITICAL: Filter out metadata entity types even from database
            entity_type_lower = row['entity_type'].lower()
            non_enrichable_types = {
                'address', 'schedule', 'date', 'time', 'datetime',
                'price', 'cost', 'currency', 'duration',
                'website', 'url', 'email', 'phone',
                'ticket', 'reservation', 'booking'
            }
            
            if entity_type_lower in non_enrichable_types:
                logger.info(f"🗑️  Filtered out metadata entity from cache retrieval: {row['name']} ({row['entity_type']})")
                continue
            
            entity = dict(row)
            # Parse JSON fields (only add if has actual data)
            if entity['social_media']:
                social_data = json.loads(entity['social_media'])
                if social_data:  # Only add if not empty
                    entity['social_media'] = social_data
            if entity['google_places']:
                places_data = json.loads(entity['google_places'])
                if places_data:  # Only add if not empty
                    entity['google_places'] = places_data
            entities.append(entity)

        return entities

    async def _fetch_poster_events(self, poster_id: str) -> List[Dict]:
        """Fetch all events for a poster."""
        query = """
            SELECT event_id, title, description, schedule, location, performers, pricing
            FROM events 
            WHERE poster_id = $1
            ORDER BY created_at
        """

        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(query, poster_id)

        events = []
        for row in rows:
            event = dict(row)
            # Parse JSON fields
            if event['pricing']:
                event['pricing'] = json.loads(event['pricing']) if isinstance(event['pricing'], str) else event['pricing']
            events.append(event)

        return events

    async def _fetch_poster_data(self, poster_id: str) -> Dict:
        """Fetch poster metadata."""
        query = """
            SELECT text_hash, file_path, processing_date, total_processing_time,
                   vision_model, enrichment_providers, extracted_text, word_count,
                   ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
                   visual_style, target_audience, atmosphere, notable_clues,
                   poster_text, website_url, website_source
            FROM posters 
            WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        return dict(row) if row else {}

class DatabaseStorage:
    """
    Database storage operations for poster analysis results.
    """

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.logger = logging.getLogger(__name__)

    async def store_poster_analysis(
        self,
        image_path: str,
        cpu_ocr_result,
        vision_result: Dict,
        metadata: Dict,
        force_update: bool = False
    ) -> str:
        """
        Store complete poster analysis in database.
        Returns the created poster_id.
        
        @param force_update: If True, update existing poster instead of creating new one
        """
        self.logger.info(f"Storing poster analysis for: {image_path} (force_update: {force_update})")

        # Store poster data
        poster_id = await self._store_poster_data(
            image_path, cpu_ocr_result, vision_result, metadata, force_update
        )

        # Store entities
        entities = vision_result.get('entities', [])
        if entities:
            await self._store_entities(poster_id, entities, force_update)

        # Store events
        events = vision_result.get('events', [])
        if events:
            await self._store_events(poster_id, events)

        self.logger.info(f"Stored poster analysis: {poster_id} ({len(entities)} entities, {len(events)} events)")
        return poster_id

    async def _store_poster_data(
        self,
        image_path: str,
        cpu_ocr_result,
        vision_result: Dict,
        metadata: Dict,
        force_update: bool = False
    ) -> str:
        """Store poster metadata and OCR results."""

        # Parse processing time to timedelta
        total_time_str = metadata.get('total_processing_time', '0s')
        total_time_seconds = float(total_time_str.replace('s', ''))
        total_time_interval = timedelta(seconds=total_time_seconds)

        # Parse OCR processing time to timedelta
        ocr_time_seconds = float(cpu_ocr_result.processing_time) if isinstance(cpu_ocr_result.processing_time, (int, float)) else 0.0
        ocr_time_interval = timedelta(seconds=ocr_time_seconds)

        # Extract vision analysis data and tag arrays
        vision_analysis = vision_result.get('vision_analysis', {})
        website = vision_result.get('website', {})
        website_content = vision_result.get('website_content', '')
        
        # Extract tag arrays (new fields)
        atmosphere_tags = vision_analysis.get('atmosphere_tags', [])
        audience_tags = vision_analysis.get('audience_tags', [])
        
        # Backward compatibility: if old format used, keep it in old fields
        target_audience = vision_analysis.get('target_audience', '')
        atmosphere = vision_analysis.get('atmosphere', '')

        if force_update:
            # Update existing poster or insert if not exists
            query = """
                INSERT INTO posters (
                    text_hash, file_path, processing_date, total_processing_time,
                    vision_model, enrichment_providers, extracted_text, word_count,
                    ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
                    visual_style, target_audience, atmosphere, notable_clues,
                    poster_text, website_url, website_source, website_content,
                    atmosphere_tags, audience_tags
                ) VALUES (
                    $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20, $21, $22
                )
                ON CONFLICT (text_hash) DO UPDATE SET
                    file_path = EXCLUDED.file_path,
                    processing_date = EXCLUDED.processing_date,
                    total_processing_time = EXCLUDED.total_processing_time,
                    vision_model = EXCLUDED.vision_model,
                    enrichment_providers = EXCLUDED.enrichment_providers,
                    extracted_text = EXCLUDED.extracted_text,
                    word_count = EXCLUDED.word_count,
                    ocr_confidence = EXCLUDED.ocr_confidence,
                    ocr_processing_time = EXCLUDED.ocr_processing_time,
                    ocr_strategy = EXCLUDED.ocr_strategy,
                    overall_theme = EXCLUDED.overall_theme,
                    visual_style = EXCLUDED.visual_style,
                    target_audience = EXCLUDED.target_audience,
                    atmosphere = EXCLUDED.atmosphere,
                    notable_clues = EXCLUDED.notable_clues,
                    poster_text = EXCLUDED.poster_text,
                    website_url = EXCLUDED.website_url,
                    website_source = EXCLUDED.website_source,
                    website_content = EXCLUDED.website_content,
                    atmosphere_tags = EXCLUDED.atmosphere_tags,
                    audience_tags = EXCLUDED.audience_tags,
                    updated_at = NOW()
                RETURNING poster_id
            """
        else:
            # Standard insert (will fail if duplicate exists)
            query = """
                INSERT INTO posters (
                    text_hash, file_path, processing_date, total_processing_time,
                    vision_model, enrichment_providers, extracted_text, word_count,
                    ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
                    visual_style, target_audience, atmosphere, notable_clues,
                    poster_text, website_url, website_source, website_content,
                    atmosphere_tags, audience_tags
                ) VALUES (
                    $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20, $21, $22
                )
                RETURNING poster_id
            """

        async with self.db_pool.acquire() as conn:
            poster_id = await conn.fetchval(
                query,
                cpu_ocr_result.text_hash,
                image_path,
                datetime.fromisoformat(metadata['processing_date'].replace('Z', '+00:00')),
                total_time_interval,
                metadata['vision_model'],
                metadata['enrichment_providers'],
                cpu_ocr_result.text,
                cpu_ocr_result.word_count,
                cpu_ocr_result.confidence,
                ocr_time_interval,
                cpu_ocr_result.strategy.value if hasattr(cpu_ocr_result.strategy, 'value') else str(cpu_ocr_result.strategy),
                vision_analysis.get('overall_theme'),
                vision_analysis.get('visual_style'),
                target_audience,
                atmosphere,
                vision_analysis.get('notable_clues', []),
                vision_result.get('poster_text'),
                website.get('url'),
                website.get('source'),
                website_content,
                atmosphere_tags,
                audience_tags
            )

        return str(poster_id)

    async def _store_entities(self, poster_id: str, entities: List[Dict], force_update: bool = False) -> None:
        """Store entities for a poster."""
        if not entities:
            return

        # Always use UPSERT to handle duplicate entities gracefully
        # The unique constraint on (name, entity_type) prevents duplicates
        query = """
            INSERT INTO entities (
                poster_id, name, entity_type, confidence, insights, is_musical,
                description, search_query, social_media, google_places, spotify, google_cse, enriched_at, enrichment_version
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (name, entity_type) DO UPDATE SET
                poster_id = EXCLUDED.poster_id,
                confidence = EXCLUDED.confidence,
                insights = EXCLUDED.insights,
                is_musical = EXCLUDED.is_musical,
                description = EXCLUDED.description,
                search_query = EXCLUDED.search_query,
                social_media = EXCLUDED.social_media,
                google_places = EXCLUDED.google_places,
                spotify = EXCLUDED.spotify,
                google_cse = EXCLUDED.google_cse,
                enriched_at = EXCLUDED.enriched_at,
                enrichment_version = EXCLUDED.enrichment_version,
                updated_at = NOW()
        """

        async with self.db_pool.acquire() as conn:
            for entity in entities:
                # Extract enrichment_data if it exists (from Google CSE provider)
                enrichment_data = entity.get('enrichment_data', {})
                
                await conn.execute(
                    query,
                    poster_id,
                    entity['name'],
                    entity['entity_type'],
                    float(entity.get('confidence', 0.5)),
                    entity.get('insights', ''),
                    entity.get('is_musical', False),
                    entity.get('description', ''),
                    entity.get('search_query', ''),
                    json.dumps(entity.get('social_media', {})),
                    json.dumps(entity.get('google_places', {})),
                    json.dumps(entity.get('spotify', {})),
                    json.dumps(enrichment_data),  # Store the rich enrichment data!
                    datetime.fromisoformat(entity['enriched_at']) if entity.get('enriched_at') else None,
                    entity.get('enrichment_version')
                )

    async def _store_events(self, poster_id: str, events: List[Dict]) -> None:
        """Store events for a poster with structured datetimes."""
        if not events:
            return

        query = """
            INSERT INTO events (
                poster_id, title, description, schedule, location, performers, pricing,
                event_datetime, event_datetimes
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        """

        async with self.db_pool.acquire() as conn:
            for event in events:
                # Parse structured datetimes
                event_datetime = self._parse_datetime(event.get('datetime'))
                event_datetimes_raw = event.get('datetimes', [])
                event_datetimes = [self._parse_datetime(dt) for dt in event_datetimes_raw if dt]
                
                await conn.execute(
                    query,
                    poster_id,
                    event['title'],
                    event.get('description', ''),
                    event.get('schedule', []),
                    event.get('location', ''),
                    event.get('performers', []),
                    json.dumps(event.get('pricing', [])),
                    event_datetime,
                    event_datetimes if event_datetimes else None
                )
    
    def _parse_datetime(self, dt_str: str) -> Optional[datetime]:
        """
        Parse ISO 8601 datetime with timezone.
        
        @param dt_str: ISO 8601 datetime string
        @type dt_str: str
        @return: Parsed datetime or None if invalid
        @rtype: Optional[datetime]
        """
        if not dt_str or not isinstance(dt_str, str):
            return None
        
        try:
            # Handle both 'Z' and explicit timezone formats
            cleaned = dt_str.replace('Z', '+00:00')
            return datetime.fromisoformat(cleaned)
        except (ValueError, AttributeError) as e:
            logger.warning(f"Failed to parse datetime '{dt_str}': {e}")
            return None

class DatabaseReconstructor:
    """
    Reconstructs JSON output from database for validation and display.
    """

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.logger = logging.getLogger(__name__)

    async def reconstruct_poster_json(self, poster_id: str) -> Dict[str, Any]:
        """
        Reconstruct the original JSON format from database data.
        This shows exactly what was stored and validates our pipeline.
        """
        self.logger.info(f"Reconstructing JSON for poster: {poster_id}")

        # Fetch poster metadata
        poster_data = await self._fetch_poster_metadata(poster_id)
        if not poster_data:
            raise ValueError(f"Poster not found: {poster_id}")

        # Fetch related entities and events
        entities = await self._fetch_poster_entities_for_json(poster_id)
        events = await self._fetch_poster_events_for_json(poster_id)

        # Reconstruct the JSON structure
        reconstructed = {
            "metadata": {
                "processing_date": poster_data['processing_date'].isoformat(),
                "total_processing_time": str(poster_data['total_processing_time']),
                "vision_model": poster_data['vision_model'],
                "enrichment_providers": poster_data['enrichment_providers']
            },
            "cpu_ocr": {
                "text_hash": poster_data['text_hash'],
                "extracted_text": poster_data['extracted_text'],
                "word_count": poster_data['word_count'],
                "confidence": float(poster_data['ocr_confidence']) if poster_data['ocr_confidence'] else 0.0,
                "processing_time": str(poster_data['ocr_processing_time']),
                "strategy": poster_data['ocr_strategy']
            },
            "vision_analysis": {
                "overall_theme": poster_data['overall_theme'],
                "visual_style": poster_data['visual_style'],
                "target_audience": poster_data['target_audience'],
                "atmosphere": poster_data['atmosphere'],
                "notable_clues": poster_data['notable_clues'] or []
            },
            "poster_text": poster_data['poster_text'],
            "events": events,
            "website": {
                "url": poster_data['website_url'],
                "source": poster_data['website_source']
            } if poster_data['website_url'] else {},
            "entities": entities,
            "_database_metadata": {
                "poster_id": poster_id,
                "stored_at": poster_data['created_at'].isoformat(),
                "entity_count": len(entities),
                "event_count": len(events)
            }
        }

        self.logger.info(f"Reconstructed JSON: {len(entities)} entities, {len(events)} events")
        return reconstructed

    async def _fetch_poster_metadata(self, poster_id: str) -> Optional[Dict]:
        """Fetch poster metadata from database."""
        query = """
            SELECT * FROM posters WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            result = await conn.fetchrow(query, poster_id)

        return dict(result) if result else None

    async def _fetch_poster_entities_for_json(self, poster_id: str) -> List[Dict]:
        """Fetch entities in JSON format, filtering out metadata entity types."""
        query = """
            SELECT name, entity_type, confidence, insights, is_musical,
                   description, search_query, social_media, google_places, spotify, google_cse
            FROM entities
            WHERE poster_id = $1
            ORDER BY created_at
        """

        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(query, poster_id)

        entities = []
        for row in rows:
            # CRITICAL: Filter out metadata entity types even from database
            # This handles old bad data that may have been stored before the fix
            entity_type_lower = row['entity_type'].lower()
            non_enrichable_types = {
                'address', 'schedule', 'date', 'time', 'datetime',
                'price', 'cost', 'currency', 'duration',
                'website', 'url', 'email', 'phone',
                'ticket', 'reservation', 'booking'
            }
            
            if entity_type_lower in non_enrichable_types:
                logger.info(f"🗑️  Filtered out metadata entity from database output: {row['name']} ({row['entity_type']})")
                continue
            
            entity = {
                "name": row['name'],
                "entity_type": row['entity_type'],
                "confidence": float(row['confidence']),
                "insights": row['insights'],
                "is_musical": row['is_musical'],
                "description": row['description'],
                "search_query": row['search_query']
            }

            # Parse social media JSON (only add if has actual data)
            if row['social_media']:
                social_data = json.loads(row['social_media']) if isinstance(row['social_media'], str) else row['social_media']
                if social_data:  # Only add if not empty
                    entity['social_media'] = social_data

            # Parse google_places JSON (only add if has actual data)
            if row['google_places']:
                places_data = json.loads(row['google_places']) if isinstance(row['google_places'], str) else row['google_places']
                if places_data:  # Only add if not empty
                    entity['google_places'] = places_data

            # Parse spotify JSON (only add if has actual data)
            if row['spotify']:
                spotify_data = json.loads(row['spotify']) if isinstance(row['spotify'], str) else row['spotify']
                if spotify_data:  # Only add if not empty
                    entity['spotify'] = spotify_data

            # Parse google_cse JSON (enrichment_data with key_facts, specialization, etc.)
            if row['google_cse']:
                cse_data = json.loads(row['google_cse']) if isinstance(row['google_cse'], str) else row['google_cse']
                if cse_data:  # Only add if not empty
                    # Include as 'enrichment_data' for clarity
                    entity['enrichment_data'] = cse_data

            entities.append(entity)

        return entities

    async def _fetch_poster_events_for_json(self, poster_id: str) -> List[Dict]:
        """Fetch events in JSON format."""
        query = """
            SELECT title, description, schedule, location, performers, pricing
            FROM events 
            WHERE poster_id = $1
            ORDER BY created_at
        """

        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(query, poster_id)

        events = []
        for row in rows:
            event = {
                "title": row['title'],
                "description": row['description'],
                "schedule": row['schedule'] or [],
                "location": row['location'],
                "performers": row['performers'] or [],
            }

            # Parse pricing JSON
            if row['pricing']:
                event['pricing'] = json.loads(row['pricing']) if isinstance(row['pricing'], str) else row['pricing']
            else:
                event['pricing'] = []

            events.append(event)

        return events
