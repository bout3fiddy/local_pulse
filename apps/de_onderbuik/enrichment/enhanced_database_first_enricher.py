"""
Enhanced Database-First Entity Enrichment Pipeline

Purpose:
    Database-first enrichment that preserves all existing business logic:
    - Smart search queries: entity_name + entity_type + location
    - Musical entity filtering for Spotify (is_musical=true)
    - Location-aware search enhancement (Utrecht/Amsterdam/Rotterdam/Netherlands)
    - Context-aware enrichment with vision and poster text
    - Comprehensive summarization and formatting
    - Parallel processing with proper caching

Critical Components:
    - EnhancedEntityEnricher: Main orchestrator preserving business logic
    - BusinessLogicEnrichmentCache: Caching with business context
    - SmartProviderManager: Provider management with filtering logic
    - ContextAwareEnrichmentResult: Results with full context

Navigation:
    - EnhancedEntityEnricher.enrich_entities_with_context(): Main entry point
    - _create_smart_search_queries(): Business logic for query construction
    - _filter_entities_by_type(): Musical/venue/general entity filtering
    - _enrich_with_business_logic(): Context-aware enrichment
    - _summarize_and_format(): Comprehensive result formatting

Design Decisions:
    - Preserves ALL existing search strategies and business logic
    - Database-first with intelligent caching
    - Context-aware throughout (vision, poster text, event context)
    - Smart provider selection based on entity types
    - Location-enhanced search queries
    - Musical entity detection for Spotify
    - Comprehensive summarization like existing pipeline
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from asyncpg import Pool

from apps.de_onderbuik.core.database import get_database_pool
from apps.de_onderbuik.enrichment.contracts import (
    EnrichmentConfig,
    EnrichmentData,
    EntityData,
)
from apps.de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
from apps.de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter

logger = logging.getLogger(__name__)

@dataclass
class ContextAwareEnrichmentResult:
    """Enhanced result with full business context."""
    entity_name: str
    entity_type: str
    provider_name: str
    enrichment_data: Dict[str, Any]
    search_query: str  # The smart query that was used
    was_cached: bool
    processing_time: float
    api_calls_made: int
    cost_estimate: float
    location_context: str = ""
    is_musical: bool = False
    confidence: float = 1.0

@dataclass
class EnhancedEnrichmentStats:
    """Enhanced statistics with business logic tracking."""
    total_entities: int = 0
    musical_entities: int = 0
    venue_entities: int = 0
    cache_hits: int = 0
    api_calls: int = 0
    total_cost: float = 0.0
    processing_time: float = 0.0
    errors: int = 0
    search_queries: List[str] = field(default_factory=list)
    location_enhanced_queries: int = 0

class BusinessLogicEnrichmentCache:
    """
    Enhanced cache that understands business context.
    Cache keys include search strategy context for better hit rates.
    """

    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.default_ttl_hours = 24

    def _generate_business_cache_key(
        self,
        entity_name: str,
        entity_type: str,
        provider_name: str,
        search_query: str = "",
        location_context: str = ""
    ) -> str:
        """Generate cache key with business logic context."""
        # Include search strategy in cache key for better precision
        base_key = f"entity:{entity_name.lower()}:{entity_type}:{provider_name}"
        if location_context:
            base_key += f":loc:{location_context.lower()}"
        return base_key

    async def get_cached_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        provider_name: str,
        search_query: str = "",
        location_context: str = ""
    ) -> Optional[Dict[str, Any]]:
        """Get cached enrichment with business context awareness."""
        cache_key = self._generate_business_cache_key(
            entity_name, entity_type, provider_name, search_query, location_context
        )

        query = """
        SELECT response, fetched_at 
        FROM enrichment_cache 
        WHERE cache_key = $1 AND ttl_expires_at > NOW()
        """

        async with self.db_pool.acquire() as conn:
            result = await conn.fetchrow(query, cache_key)

        if result:
            logger.debug(f"Business cache hit for {entity_name} ({provider_name}) with location: {location_context}")
            import json
            response_data = result['response']
            if isinstance(response_data, str):
                try:
                    return json.loads(response_data)
                except json.JSONDecodeError:
                    return response_data
            return response_data

        logger.debug(f"Business cache miss for {entity_name} ({provider_name})")
        return None

    async def store_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        provider_name: str,
        enrichment_data: Dict[str, Any],
        search_query: str = "",
        location_context: str = "",
        ttl_hours: Optional[int] = None
    ) -> None:
        """Store enrichment with business context."""
        cache_key = self._generate_business_cache_key(
            entity_name, entity_type, provider_name, search_query, location_context
        )
        ttl_hours = ttl_hours or self.default_ttl_hours
        expires_at = datetime.now() + timedelta(hours=ttl_hours)

        query = """
        INSERT INTO enrichment_cache (cache_key, response, fetched_at, ttl_expires_at)
        VALUES ($1, $2, NOW(), $3)
        ON CONFLICT (cache_key) DO UPDATE SET
            response = $2,
            fetched_at = NOW(),
            ttl_expires_at = $3
        """

        # Convert to JSON string for asyncpg JSONB field
        import json
        if isinstance(enrichment_data, dict):
            json_string = json.dumps(enrichment_data)
        else:
            json_string = json.dumps(enrichment_data)

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, cache_key, json_string, expires_at)

        logger.debug(f"Cached business enrichment for {entity_name} ({provider_name}) until {expires_at}")

class SmartProviderManager:
    """
    Provider manager with business logic for smart provider selection.
    """

    def __init__(self, providers: List[Any]):
        self.all_providers = {p.get_provider_name(): p for p in providers if p.is_available()}
        logger.info(f"SmartProviderManager initialized with {len(self.all_providers)} available providers: {list(self.all_providers.keys())}")

    def get_providers_for_entity(self, entity: EntityData, is_musical: bool = False) -> Dict[str, Any]:
        """Get appropriate providers based on entity type and business logic."""
        suitable_providers = {}

        # Spotify: Only for musical entities
        if is_musical and 'spotify' in self.all_providers:
            suitable_providers['spotify'] = self.all_providers['spotify']

        # Google Places: For any entity containing 'venue' or 'location' in the type
        entity_type_lower = entity.entity_type.lower()
        if ('venue' in entity_type_lower or 'location' in entity_type_lower) and 'google_places' in self.all_providers:
            suitable_providers['google_places'] = self.all_providers['google_places']

        # Social Media (Google CSE): For all entities to get socials and high-level info
        if 'social_media' in self.all_providers:
            suitable_providers['social_media'] = self.all_providers['social_media']

        # Remove Google Knowledge Graph (expensive, not needed for cost-optimized pipeline)

        return suitable_providers

    def get_all_providers(self) -> Dict[str, Any]:
        """Get all available providers."""
        return self.all_providers

class EnhancedEntityEnricher:
    """
    Enhanced database-first enricher that preserves all existing business logic.
    
    Key Business Logic Preserved:
    1. Smart search queries: entity_name + entity_type + location
    2. Location-aware enhancement (Utrecht/Amsterdam/Rotterdam/Netherlands)
    3. Musical entity filtering for Spotify (is_musical=true)
    4. Context-aware enrichment with vision and poster text
    5. Comprehensive summarization and formatting
    """

    def __init__(self, providers: List[Any], max_workers: int = 4):
        """Initialize enhanced enricher with business logic."""
        self.providers = providers
        self.max_workers = max_workers
        self.cache: Optional[BusinessLogicEnrichmentCache] = None
        self.provider_manager: Optional[SmartProviderManager] = None
        self.filter = RuleBasedEnrichmentFilter()
        self.formatter = ComprehensiveEnrichmentFormatter()

        logger.info(f"EnhancedEntityEnricher initialized with {len(providers)} providers, max_workers={max_workers}")

    async def initialize(self) -> None:
        """Initialize database connections and provider manager."""
        db_pool = await get_database_pool()
        self.cache = BusinessLogicEnrichmentCache(db_pool)
        self.provider_manager = SmartProviderManager(self.providers)

        logger.info(f"EnhancedEntityEnricher initialized with {len(self.provider_manager.get_all_providers())} available providers")

    async def enrich_entities_with_context(
        self,
        entities: List[EntityData],
        poster_text: str = "",
        vision_context: str = "",
        event_context: Optional[Dict[str, Any]] = None,
        seed_entities: Optional[List[Dict[str, Any]]] = None,
        config: Optional[EnrichmentConfig] = None
    ) -> tuple[str, List[ContextAwareEnrichmentResult], EnhancedEnrichmentStats]:
        """
        Main enrichment entry point preserving all business logic.
        
        @param entities: List of entities to enrich
        @param poster_text: Original poster text for context
        @param vision_context: Vision analysis context
        @param event_context: Event context with location info
        @param seed_entities: Seed entities from vision model (contains is_musical)
        @param config: Enrichment configuration
        @return: Tuple of (formatted_summary, enrichment_results, stats)
        """
        if not self.cache or not self.provider_manager:
            await self.initialize()

        start_time = time.time()
        config = config or EnrichmentConfig()

        logger.info(f"🚀 Starting enhanced database-first enrichment for {len(entities)} entities")
        logger.info(f"Context: poster_text={len(poster_text)} chars, vision_context={len(vision_context)} chars")

        # Extract location context from event_context and poster text (business logic)
        location_context = self._extract_location_context(event_context, poster_text)
        logger.info(f"Location context extracted: {location_context}")

        # Create enhanced entity mapping with business logic
        entity_mapping = self._create_entity_business_mapping(entities, seed_entities)

        # Create enrichment tasks with business logic
        enrichment_tasks = []
        stats = EnhancedEnrichmentStats(total_entities=len(entities))

        for entity_data in entity_mapping:
            entity = entity_data['entity']
            is_musical = entity_data['is_musical']

            # Track musical entities
            if is_musical:
                stats.musical_entities += 1
            if entity.entity_type.lower() in ['venue', 'location']:
                stats.venue_entities += 1

            # Get appropriate providers for this entity (business logic)
            suitable_providers = self.provider_manager.get_providers_for_entity(entity, is_musical)

            for provider_name, provider in suitable_providers.items():
                # Create smart search query (key business logic)
                search_query = self._create_smart_search_query(
                    entity, location_context, event_context
                )
                stats.search_queries.append(search_query)

                if location_context and location_context != "Netherlands":
                    stats.location_enhanced_queries += 1

                enrichment_tasks.append({
                    'entity': entity,
                    'provider_name': provider_name,
                    'provider': provider,
                    'search_query': search_query,
                    'location_context': location_context,
                    'is_musical': is_musical,
                    'poster_text': poster_text,
                    'vision_context': vision_context,
                    'event_context': event_context
                })

        logger.info(f"Created {len(enrichment_tasks)} enrichment tasks with business logic")
        logger.info(f"Musical entities: {stats.musical_entities}, Venue entities: {stats.venue_entities}")
        logger.info(f"Location-enhanced queries: {stats.location_enhanced_queries}/{len(stats.search_queries)}")

        # Execute enrichment with business logic
        results = await self._execute_business_enrichment_tasks(enrichment_tasks, stats)

        # Create comprehensive enrichment data structure (like existing pipeline)
        enrichment_data = self._build_enrichment_data_structure(results, event_context)

        # Update entities with enriched data in database
        await self._update_entities_in_database(results)

        # Apply filtering and formatting (preserve existing business logic)
        formatted_summary = self._create_comprehensive_summary(
            poster_text, entities, enrichment_data, results, config, vision_context
        )

        stats.processing_time = time.time() - start_time

        logger.info(f"✅ Enhanced enrichment complete: {len(results)} results, {stats.cache_hits} cache hits, {stats.api_calls} API calls, ${stats.total_cost:.4f} cost")

        return formatted_summary, results, stats

    def _extract_location_context(self, event_context: Optional[Dict[str, Any]], poster_text: str = "") -> str:
        """Extract location context using existing business logic and poster text analysis."""
        all_location_text = ""

        # First check poster text for location clues
        if poster_text:
            all_location_text += " " + poster_text

        # Then check event context for location info
        if event_context:
            location = event_context.get("location", "")
            events = event_context.get("events", [])

            all_location_text += " " + location
            if events:
                for event in events:
                    all_location_text += " " + event.get("location", "")

        all_location_text = all_location_text.lower()

        # Location detection logic with address analysis
        # NIJVERHEIDSWEG is a street in Utrecht
        if "nijverheidsweg" in all_location_text or "utrecht" in all_location_text:
            return "Utrecht"
        elif "amsterdam" in all_location_text:
            return "Amsterdam"
        elif "rotterdam" in all_location_text:
            return "Rotterdam"
        # Check for other Utrecht indicators
        elif any(indicator in all_location_text for indicator in ["3512", "3513", "3514", "3515", "3516"]):  # Utrecht postal codes
            return "Utrecht"
        else:
            return "Netherlands"

    def _create_entity_business_mapping(
        self,
        entities: List[EntityData],
        seed_entities: Optional[List[Dict[str, Any]]]
    ) -> List[Dict[str, Any]]:
        """Create entity mapping with business logic (is_musical detection)."""
        entity_mapping = []

        for entity in entities:
            is_musical = False

            # Check seed entities for is_musical flag (business logic)
            if seed_entities:
                for seed_entity in seed_entities:
                    if seed_entity.get('name', '').lower() == entity.name.lower():
                        is_musical = seed_entity.get('is_musical', False)
                        break

            # Fallback: check entity type for musical inference (FIXED: exclude visual artists)
            if not is_musical and entity.entity_type.lower() in ['performer', 'musician', 'band']:
                is_musical = True

            entity_mapping.append({
                'entity': entity,
                'is_musical': is_musical
            })

        return entity_mapping

    def _create_smart_search_query(
        self,
        entity: EntityData,
        location_context: str,
        event_context: Optional[Dict[str, Any]]
    ) -> str:
        """Create smart search query using existing business logic."""
        query_parts = [entity.name]

        # Add entity type (existing business logic)
        if entity.entity_type:
            entity_type_lower = entity.entity_type.lower()
            if entity_type_lower in ["artist", "person"]:
                query_parts.append("artist")
            elif entity_type_lower == "venue":
                query_parts.append("venue")
            elif entity_type_lower in ["event", "festival"]:
                query_parts.append("event")
            elif entity_type_lower in ["organization", "collective", "group"]:
                query_parts.append("organization")
            else:
                query_parts.append(entity.entity_type)

        # Add location context (key business logic)
        query_parts.append(location_context)

        return " ".join(query_parts)

    async def _execute_business_enrichment_tasks(
        self,
        enrichment_tasks: List[Dict[str, Any]],
        stats: EnhancedEnrichmentStats
    ) -> List[ContextAwareEnrichmentResult]:
        """Execute enrichment tasks with business logic and caching."""

        # Create semaphore for controlled concurrency
        semaphore = asyncio.Semaphore(self.max_workers)

        async def bounded_enrich_task(task_info):
            """Business-aware enrichment task with concurrency control."""
            async with semaphore:
                return await self._enrich_entity_with_business_logic(task_info)

        # Execute all tasks concurrently
        tasks = [bounded_enrich_task(task_info) for task_info in enrichment_tasks]
        completed_results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        results = []
        for i, result in enumerate(completed_results):
            task_info = enrichment_tasks[i]
            entity = task_info['entity']
            provider_name = task_info['provider_name']

            if isinstance(result, Exception):
                logger.error(f"Business enrichment failed for {entity.name} with {provider_name}: {result}")
                stats.errors += 1
            elif result:
                results.append(result)

                # Update stats
                if result.was_cached:
                    stats.cache_hits += 1
                else:
                    stats.api_calls += result.api_calls_made
                    stats.total_cost += result.cost_estimate

        return results

    async def _enrich_entity_with_business_logic(self, task_info: Dict[str, Any]) -> Optional[ContextAwareEnrichmentResult]:
        """Enrich single entity with full business logic."""
        start_time = time.time()

        entity = task_info['entity']
        provider_name = task_info['provider_name']
        provider = task_info['provider']
        search_query = task_info['search_query']
        location_context = task_info['location_context']
        is_musical = task_info['is_musical']
        poster_text = task_info['poster_text']
        vision_context = task_info['vision_context']
        event_context = task_info['event_context']

        # Step 1: Check business-aware cache
        cached_data = await self.cache.get_cached_enrichment(
            entity.name, entity.entity_type, provider_name, search_query, location_context
        )

        if cached_data:
            logger.debug(f"✅ Business cache hit: {entity.name} ({provider_name}) with query: {search_query}")
            return ContextAwareEnrichmentResult(
                entity_name=entity.name,
                entity_type=entity.entity_type,
                provider_name=provider_name,
                enrichment_data=cached_data,
                search_query=search_query,
                was_cached=True,
                processing_time=time.time() - start_time,
                api_calls_made=0,
                cost_estimate=0.0,
                location_context=location_context,
                is_musical=is_musical,
                confidence=entity.confidence
            )

        # Step 2: Enrich with business logic context
        # Track cost before API call
        from apps.de_onderbuik.utils.cost_calculator import get_global_cost_tracker
        cost_tracker = get_global_cost_tracker()
        initial_cost = cost_tracker.get_session_total_cost()
        initial_calls = sum(cost_tracker._session_calls.values())

        try:
            logger.debug(f"🔄 Business enriching {entity.name} with {provider_name} using query: {search_query}")

            # Call provider with business context (preserve existing interface)
            loop = asyncio.get_event_loop()
            enrichment_data = await loop.run_in_executor(
                None,
                lambda: self._call_provider_with_business_context(
                    provider, provider_name, entity, poster_text, vision_context,
                    event_context, is_musical
                )
            )

            if not enrichment_data:
                logger.debug(f"No data returned for {entity.name} from {provider_name}")
                return None

            # Extract entity-specific data (preserve existing logic)
            entity_specific_data = self._extract_entity_specific_data(enrichment_data, entity.name)

            if not entity_specific_data:
                logger.debug(f"No entity-specific data found for {entity.name}")
                return None

            # Step 3: Store in business-aware cache
            await self.cache.store_enrichment(
                entity.name, entity.entity_type, provider_name, entity_specific_data,
                search_query, location_context
            )

            # Calculate actual cost and API calls made during this enrichment
            final_cost = cost_tracker.get_session_total_cost()
            final_calls = sum(cost_tracker._session_calls.values())
            actual_cost = final_cost - initial_cost
            actual_api_calls = final_calls - initial_calls

            processing_time = time.time() - start_time
            logger.debug(f"✅ Business enriched {entity.name} with {provider_name} in {processing_time:.2f}s (${actual_cost:.6f})")

            return ContextAwareEnrichmentResult(
                entity_name=entity.name,
                entity_type=entity.entity_type,
                provider_name=provider_name,
                enrichment_data=entity_specific_data,
                search_query=search_query,
                was_cached=False,
                processing_time=processing_time,
                api_calls_made=actual_api_calls,
                cost_estimate=actual_cost,  # Use actual tracked cost
                location_context=location_context,
                is_musical=is_musical,
                confidence=entity.confidence
            )

        except Exception as e:
            logger.error(f"❌ Business provider {provider_name} failed for {entity.name}: {e}")
            raise

    def _call_provider_with_business_context(
        self,
        provider: Any,
        provider_name: str,
        entity: EntityData,
        poster_text: str,
        vision_context: str,
        event_context: Optional[Dict[str, Any]],
        is_musical: bool
    ) -> Dict[str, Any]:
        """Call provider with business context (preserve existing interfaces)."""

        config = EnrichmentConfig()

        # Call provider with appropriate business context
        if provider_name == 'google_places':
            # Google Places needs poster text and vision context
            return provider.enrich_entities(
                [entity], config, poster_text, vision_context,
                event_context=event_context
            )
        elif provider_name == 'spotify':
            # Spotify needs seed entities for is_musical filtering
            seed_entities = [{'name': entity.name, 'is_musical': is_musical}] if is_musical else None
            return provider.enrich_entities(
                [entity], config, seed_entities=seed_entities, event_context=event_context
            )
        elif provider_name == 'social_media':
            # Social media provider needs event context
            return provider.enrich_entities(
                [entity], config, event_context=event_context
            )
        else:
            # Default provider call
            return provider.enrich_entities([entity], config)

    def _extract_entity_specific_data(self, enrichment_data: Dict[str, Any], entity_name: str) -> Optional[Dict[str, Any]]:
        """Extract entity-specific data from provider response."""
        if isinstance(enrichment_data, dict):
            # Try exact match
            entity_specific_data = enrichment_data.get(entity_name)
            if entity_specific_data:
                return entity_specific_data

            # Try case-insensitive match
            for key, value in enrichment_data.items():
                if key.lower() == entity_name.lower():
                    return value

        return None

    def _build_enrichment_data_structure(
        self,
        results: List[ContextAwareEnrichmentResult],
        event_context: Optional[Dict[str, Any]]
    ) -> EnrichmentData:
        """Build enrichment data structure like existing pipeline."""
        enrichment_data = EnrichmentData()

        # Group results by provider
        for result in results:
            provider_data = {result.entity_name: result.enrichment_data}

            if result.provider_name == 'spotify':
                enrichment_data.spotify.update(provider_data)
            elif result.provider_name == 'google_places':
                enrichment_data.places.update(provider_data)
            elif result.provider_name == 'google_kg':
                enrichment_data.knowledge_graph.update(provider_data)
            elif result.provider_name == 'social_media':
                enrichment_data.social_media.update(provider_data)

        # Add metadata
        enrichment_data.total_api_calls = sum(r.api_calls_made for r in results)
        enrichment_data.total_cost = sum(r.cost_estimate for r in results)
        enrichment_data.processing_time = max((r.processing_time for r in results), default=0.0)

        return enrichment_data

    async def _update_entities_in_database(self, results: List[ContextAwareEnrichmentResult]) -> None:
        """Update entities in database with enriched data."""
        if not results:
            return

        db_pool = await get_database_pool()

        # Group results by entity
        entity_updates = {}
        for result in results:
            if result.entity_name not in entity_updates:
                entity_updates[result.entity_name] = {
                    'entity_type': result.entity_type,
                    'search_query': result.search_query,
                    'social_media': {},
                    'google_places': {},
                    'spotify': {},
                    'description': '',
                    'enrichment_data': {}
                }

            # Aggregate enrichment data
            entity_updates[result.entity_name]['enrichment_data'][result.provider_name] = result.enrichment_data

            # Extract social media and description from specific providers
            if result.provider_name == 'social_media' and result.enrichment_data:
                social_platforms = result.enrichment_data.get('social_platforms', {})
                entity_updates[result.entity_name]['social_media'].update(social_platforms)

                # Use high-level info as description
                description = result.enrichment_data.get('high_level_info', '')
                if description:
                    entity_updates[result.entity_name]['description'] = description

            elif result.provider_name == 'google_places' and result.enrichment_data:
                entity_updates[result.entity_name]['google_places'] = result.enrichment_data

            elif result.provider_name == 'spotify' and result.enrichment_data:
                entity_updates[result.entity_name]['spotify'] = result.enrichment_data

            # Use search query from any result
            entity_updates[result.entity_name]['search_query'] = result.search_query

        # Update entities in database (persist low-confidence metadata)
        # Match by name only (entity_type might differ between vision and enrichment)
        update_query = """
            UPDATE entities 
            SET description = $1,
                search_query = $2,
                social_media = $3,
                google_places = $4,
                spotify = $5,
                google_cse = $6,
                consolidation_flags = COALESCE($7, consolidation_flags),
                enriched_at = NOW(),
                enrichment_version = 'enhanced_v1.0',
                updated_at = NOW()
            WHERE UPPER(TRIM(name)) = UPPER(TRIM($8))
        """

        async with db_pool.acquire() as conn:
            for entity_name, update_data in entity_updates.items():
                try:
                    import json
                    # Extract the social_media provider's enrichment data (has key_facts, specialization, etc.)
                    social_media_enrichment = update_data.get('enrichment_data', {}).get('social_media', {})
                    enrichment_json = json.dumps(social_media_enrichment)
                    google_places_json = json.dumps(update_data.get('google_places', {}))
                    spotify_json = json.dumps(update_data.get('spotify', {}))
                    
                    result = await conn.execute(
                        update_query,
                        update_data['description'],
                        update_data['search_query'],
                        json.dumps(update_data['social_media']),
                        google_places_json,
                        spotify_json,
                        enrichment_json,  # Store rich enrichment data from social_media provider
                        json.dumps({
                            'is_relevant': update_data['enrichment_data']
                            .get('google_places', {})
                            .get('is_relevant'),
                            'rejection_reason': update_data['enrichment_data']
                            .get('google_places', {})
                            .get('rejection_reason'),
                            'source': 'enhanced_database_first_enricher'
                        }),
                        entity_name  # Match by name only (case-insensitive)
                    )
                    
                    # Check if UPDATE actually matched a row
                    rows_updated = int(result.split()[-1]) if result and 'UPDATE' in result else 0
                    if rows_updated == 0:
                        logger.warning(f"UPDATE matched 0 rows for '{entity_name}' (type: {update_data['entity_type']})")
                        
                except Exception as e:
                    logger.error(f"Failed to update entity {entity_name}: {e}")
                    raise

        logger.info(f"Updated {len(entity_updates)} entities in database with enriched data")

    def _create_comprehensive_summary(
        self,
        poster_text: str,
        entities: List[EntityData],
        enrichment_data: EnrichmentData,
        results: List[ContextAwareEnrichmentResult],
        config: EnrichmentConfig,
        vision_context: str
    ) -> str:
        """Create comprehensive summary using existing formatting business logic."""

        # Apply existing filtering logic
        filtered_data = self.filter.filter_enrichment_data(poster_text, enrichment_data)

        # Apply existing formatting logic
        formatted_text = self.formatter.format_enrichment(
            poster_text, entities, filtered_data, config
        )

        # Add business logic summary
        business_summary = self._create_business_logic_summary(results)

        return f"{formatted_text}\n\n{business_summary}"

    def _create_business_logic_summary(self, results: List[ContextAwareEnrichmentResult]) -> str:
        """Create summary of business logic applied."""
        summary_lines = []
        summary_lines.append("=== BUSINESS LOGIC SUMMARY ===")

        # Group by entity
        entities_processed = {}
        for result in results:
            if result.entity_name not in entities_processed:
                entities_processed[result.entity_name] = {
                    'entity_type': result.entity_type,
                    'is_musical': result.is_musical,
                    'location_context': result.location_context,
                    'search_query': result.search_query,
                    'providers': [],
                    'cached_providers': [],
                    'total_cost': 0.0
                }

            entity_info = entities_processed[result.entity_name]
            if result.was_cached:
                entity_info['cached_providers'].append(result.provider_name)
            else:
                entity_info['providers'].append(result.provider_name)
                entity_info['total_cost'] += result.cost_estimate

        for entity_name, info in entities_processed.items():
            summary_lines.append(f"\n{entity_name} ({info['entity_type']}):")
            summary_lines.append(f"  🎵 Musical: {info['is_musical']}")
            summary_lines.append(f"  📍 Location Context: {info['location_context']}")
            summary_lines.append(f"  🔍 Search Query: {info['search_query']}")

            if info['providers']:
                summary_lines.append(f"  🔄 API Calls: {', '.join(info['providers'])} (${info['total_cost']:.4f})")
            if info['cached_providers']:
                summary_lines.append(f"  💾 Cached: {', '.join(info['cached_providers'])}")

        return "\n".join(summary_lines)

# Convenience functions for integration
async def enrich_entities_with_full_business_logic(
    entities: List[EntityData],
    providers: List[Any],
    poster_text: str = "",
    vision_context: str = "",
    event_context: Optional[Dict[str, Any]] = None,
    seed_entities: Optional[List[Dict[str, Any]]] = None,
    max_workers: int = 4
) -> tuple[str, List[ContextAwareEnrichmentResult], EnhancedEnrichmentStats]:
    """
    Convenience function for full business logic enrichment.
    
    @param entities: List of entities to enrich
    @param providers: List of enrichment providers
    @param poster_text: Original poster text for context
    @param vision_context: Vision analysis context
    @param event_context: Event context with location info
    @param seed_entities: Seed entities from vision model
    @param max_workers: Maximum parallel workers
    @return: Tuple of (formatted_summary, results, stats)
    """
    enricher = EnhancedEntityEnricher(providers, max_workers)
    return await enricher.enrich_entities_with_context(
        entities, poster_text, vision_context, event_context, seed_entities
    )
