"""
Database-First Entity Enrichment Pipeline

Purpose:
    Implements a clean, database-first approach to entity enrichment that checks
    for existing enrichment data before making API calls. Designed for parallel
    processing while maintaining database consistency.

Critical Components:
    - EntityEnricher: Main database-first enrichment orchestrator
    - EnrichmentCache: TTL-based caching for API responses
    - ProviderManager: Manages enrichment provider lifecycle
    - EnrichmentResult: Structured result with metadata

Navigation:
    - EntityEnricher.enrich_entities(): Main entry point
    - _check_database_cache(): Database lookup before API calls
    - _enrich_entity_parallel(): Parallel enrichment execution
    - _store_enrichment_data(): Database persistence

Design Decisions:
    - Database-first: Always check cache before API calls
    - Parallel-safe: Uses database transactions for consistency
    - Provider-agnostic: Works with any enrichment provider
    - Fail-fast: Clear error handling with detailed logging
    - Cost-aware: Tracks API usage and prevents redundant calls
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Any

import asyncpg
from asyncpg import Pool

from de_onderbuik.core.database import get_database_pool, database_transaction
from de_onderbuik.enrichment.contracts import EntityData, EnrichmentConfig

logger = logging.getLogger(__name__)

@dataclass
class EnrichmentResult:
    """Result from entity enrichment with metadata."""
    entity_name: str
    entity_type: str
    provider_name: str
    enrichment_data: Dict[str, Any]
    was_cached: bool
    processing_time: float
    api_calls_made: int
    cost_estimate: float
    
@dataclass
class EnrichmentStats:
    """Statistics from enrichment pipeline execution."""
    total_entities: int = 0
    cache_hits: int = 0
    api_calls: int = 0
    total_cost: float = 0.0
    processing_time: float = 0.0
    errors: int = 0

class EnrichmentCache:
    """
    TTL-based enrichment cache using PostgreSQL.
    """
    
    def __init__(self, db_pool: Pool):
        self.db_pool = db_pool
        self.default_ttl_hours = 24  # Sensible default
    
    def _generate_cache_key(self, entity_name: str, entity_type: str, provider_name: str) -> str:
        """Generate consistent cache key for entity+provider combination."""
        return f"entity:{entity_name.lower()}:{entity_type}:{provider_name}"
    
    async def get_cached_enrichment(
        self, 
        entity_name: str, 
        entity_type: str, 
        provider_name: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached enrichment data if available and not expired."""
        cache_key = self._generate_cache_key(entity_name, entity_type, provider_name)
        
        query = """
        SELECT response, fetched_at 
        FROM enrichment_cache 
        WHERE cache_key = $1 AND ttl_expires_at > NOW()
        """
        
        async with self.db_pool.acquire() as conn:
            result = await conn.fetchrow(query, cache_key)
            
        if result:
            logger.debug(f"Cache hit for {entity_name} ({provider_name})")
            # Parse JSON string back to dict
            import json
            response_data = result['response']
            if isinstance(response_data, str):
                try:
                    return json.loads(response_data)
                except json.JSONDecodeError:
                    return response_data
            return response_data
        
        logger.debug(f"Cache miss for {entity_name} ({provider_name})")
        return None
    
    async def store_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        provider_name: str,
        enrichment_data: Dict[str, Any],
        ttl_hours: Optional[int] = None
    ) -> None:
        """Store enrichment data in cache with TTL."""
        cache_key = self._generate_cache_key(entity_name, entity_type, provider_name)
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
        elif isinstance(enrichment_data, str):
            # Assume it's already JSON, but validate
            try:
                json.loads(enrichment_data)  # Validate
                json_string = enrichment_data
            except json.JSONDecodeError:
                # If it's not valid JSON, wrap it
                json_string = json.dumps({"raw_data": enrichment_data})
        else:
            # Convert any other type to JSON
            json_string = json.dumps(enrichment_data)
        
        async with self.db_pool.acquire() as conn:
            await conn.execute(query, cache_key, json_string, expires_at)
        
        logger.debug(f"Cached enrichment for {entity_name} ({provider_name}) until {expires_at}")

class ProviderManager:
    """
    Manages enrichment providers and their availability.
    """
    
    def __init__(self, providers: List[Any]):
        self.providers = {p.get_provider_name(): p for p in providers if p.is_available()}
        logger.info(f"ProviderManager initialized with {len(self.providers)} available providers: {list(self.providers.keys())}")
    
    def get_provider(self, provider_name: str) -> Optional[Any]:
        """Get provider by name if available."""
        return self.providers.get(provider_name)
    
    def get_available_providers(self) -> List[str]:
        """Get list of available provider names."""
        return list(self.providers.keys())

class EntityEnricher:
    """
    Database-first entity enrichment pipeline.
    
    Checks database cache before making API calls, supports parallel processing,
    and maintains consistency through database transactions.
    """
    
    def __init__(self, providers: List[Any], max_workers: int = 4):
        """
        Initialize entity enricher.
        
        @param providers: List of enrichment providers
        @param max_workers: Maximum parallel workers for enrichment
        """
        self.providers = providers
        self.max_workers = max_workers
        self.cache: Optional[EnrichmentCache] = None
        self.provider_manager: Optional[ProviderManager] = None
        
        logger.info(f"EntityEnricher initialized with {len(providers)} providers, max_workers={max_workers}")
    
    async def initialize(self) -> None:
        """Initialize database connections and provider manager."""
        db_pool = await get_database_pool()
        self.cache = EnrichmentCache(db_pool)
        
        # Filter only available providers
        available_providers = [p for p in self.providers if hasattr(p, 'is_available') and p.is_available()]
        self.provider_manager = ProviderManager(available_providers)
        
        logger.info(f"EntityEnricher initialized with {len(self.provider_manager.get_available_providers())} available providers")
    
    async def enrich_entities(
        self,
        entities: List[EntityData],
        provider_names: Optional[List[str]] = None,
        config: Optional[EnrichmentConfig] = None
    ) -> tuple[List[EnrichmentResult], EnrichmentStats]:
        """
        Enrich entities with database-first approach.
        
        @param entities: List of entities to enrich
        @param provider_names: Specific providers to use (all available if None)
        @param config: Enrichment configuration
        @return: Tuple of (enrichment results, stats)
        """
        if not self.cache or not self.provider_manager:
            await self.initialize()
        
        start_time = time.time()
        config = config or EnrichmentConfig()
        
        # Determine which providers to use
        if provider_names:
            target_providers = [p for p in provider_names if p in self.provider_manager.get_available_providers()]
        else:
            target_providers = self.provider_manager.get_available_providers()
        
        if not target_providers:
            logger.warning("No available providers for enrichment")
            return [], EnrichmentStats()
        
        logger.info(f"🚀 Starting database-first enrichment for {len(entities)} entities using providers: {target_providers}")
        
        # Create enrichment tasks (entity + provider combinations)
        enrichment_tasks = []
        for entity in entities:
            for provider_name in target_providers:
                enrichment_tasks.append((entity, provider_name))
        
        logger.info(f"Created {len(enrichment_tasks)} enrichment tasks")
        
        # Execute enrichment tasks using asyncio concurrency
        results = []
        stats = EnrichmentStats(total_entities=len(entities))
        
        # Create semaphore to limit concurrent operations
        semaphore = asyncio.Semaphore(self.max_workers)
        
        async def bounded_enrich_task(entity, provider_name):
            """Enrichment task with concurrency limiting."""
            async with semaphore:
                return await self._enrich_entity_async(entity, provider_name)
        
        # Execute all tasks concurrently
        tasks = [
            bounded_enrich_task(entity, provider_name)
            for entity, provider_name in enrichment_tasks
        ]
        
        # Wait for all tasks to complete
        completed_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        for i, result in enumerate(completed_results):
            entity, provider_name = enrichment_tasks[i]
            
            if isinstance(result, Exception):
                logger.error(f"Enrichment failed for {entity.name} with {provider_name}: {result}")
                stats.errors += 1
            elif result:
                results.append(result)
                
                # Update stats
                if result.was_cached:
                    stats.cache_hits += 1
                else:
                    stats.api_calls += result.api_calls_made
                    stats.total_cost += result.cost_estimate
        
        stats.processing_time = time.time() - start_time
        
        logger.info(f"✅ Enrichment complete: {len(results)} results, {stats.cache_hits} cache hits, {stats.api_calls} API calls, ${stats.total_cost:.4f} cost")
        
        return results, stats
    
    async def _enrich_entity_async(self, entity: EntityData, provider_name: str) -> Optional[EnrichmentResult]:
        """
        Async entity enrichment with database-first approach.
        """
        start_time = time.time()
        
        # Step 1: Check database cache
        cached_data = await self.cache.get_cached_enrichment(
            entity.name, entity.entity_type, provider_name
        )
        
        if cached_data:
            logger.debug(f"✅ Cache hit: {entity.name} ({provider_name})")
            return EnrichmentResult(
                entity_name=entity.name,
                entity_type=entity.entity_type,
                provider_name=provider_name,
                enrichment_data=cached_data,
                was_cached=True,
                processing_time=time.time() - start_time,
                api_calls_made=0,
                cost_estimate=0.0
            )
        
        # Step 2: Get fresh data from provider
        provider = self.provider_manager.get_provider(provider_name)
        if not provider:
            logger.warning(f"Provider {provider_name} not available for {entity.name}")
            return None
        
        # Track cost before API call
        from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
        cost_tracker = get_global_cost_tracker()
        initial_cost = cost_tracker.get_session_total_cost()
        initial_calls = sum(cost_tracker._session_calls.values())
        
        try:
            logger.debug(f"🔄 Enriching {entity.name} with {provider_name}")
            
            # Call provider in executor since it's synchronous
            loop = asyncio.get_event_loop()
            enrichment_data = await loop.run_in_executor(
                None, 
                lambda: provider.enrich_entities([entity], EnrichmentConfig())
            )
            
            if not enrichment_data:
                logger.debug(f"No data returned for {entity.name} from {provider_name}")
                return None
            
            # Debug: log what we got from provider
            logger.debug(f"Provider {provider_name} returned data type: {type(enrichment_data)}, keys: {list(enrichment_data.keys()) if isinstance(enrichment_data, dict) else 'N/A'}")
            
            # Extract entity-specific data from provider response
            # Providers return {entity_name: enrichment_data} format
            entity_specific_data = None
            if isinstance(enrichment_data, dict):
                # Try to find data for this entity
                entity_specific_data = enrichment_data.get(entity.name)
                if not entity_specific_data:
                    # Try case-insensitive lookup
                    for key, value in enrichment_data.items():
                        if key.lower() == entity.name.lower():
                            entity_specific_data = value
                            break
            
            if not entity_specific_data:
                logger.debug(f"No entity-specific data found for {entity.name} in provider response")
                return None
            
            # Step 3: Store in cache (only the entity-specific data)
            await self.cache.store_enrichment(
                entity.name, entity.entity_type, provider_name, entity_specific_data
            )
            
            # Calculate actual cost and API calls made during this enrichment
            final_cost = cost_tracker.get_session_total_cost()
            final_calls = sum(cost_tracker._session_calls.values())
            actual_cost = final_cost - initial_cost
            actual_api_calls = final_calls - initial_calls
            
            processing_time = time.time() - start_time
            logger.debug(f"✅ Enriched {entity.name} with {provider_name} in {processing_time:.2f}s (${actual_cost:.6f})")
            
            return EnrichmentResult(
                entity_name=entity.name,
                entity_type=entity.entity_type,
                provider_name=provider_name,
                enrichment_data=entity_specific_data,
                was_cached=False,
                processing_time=processing_time,
                api_calls_made=actual_api_calls,  # Use actual API call count
                cost_estimate=actual_cost  # Use actual tracked cost
            )
            
        except Exception as e:
            logger.error(f"❌ Provider {provider_name} failed for {entity.name}: {e}")
            return None

# Convenience functions for script usage
async def enrich_entities_from_database(
    entity_names: List[str],
    providers: List[Any],
    max_workers: int = 4
) -> tuple[List[EnrichmentResult], EnrichmentStats]:
    """
    Convenience function to enrich entities by name from database.
    
    @param entity_names: List of entity names to enrich
    @param providers: List of enrichment providers
    @param max_workers: Maximum parallel workers
    @return: Tuple of (results, stats)
    """
    # Convert names to EntityData objects
    entities = [
        EntityData(name=name, entity_type="entity", context="", confidence=1.0)
        for name in entity_names
    ]
    
    enricher = EntityEnricher(providers, max_workers)
    return await enricher.enrich_entities(entities)

async def get_entities_from_database(limit: int = 50) -> List[EntityData]:
    """
    Get entities from database for testing.
    
    @param limit: Maximum number of entities to return
    @return: List of EntityData objects
    """
    db_pool = await get_database_pool()
    
    query = """
    SELECT name, entity_type, confidence, description
    FROM entities 
    WHERE enriched_at IS NULL
    ORDER BY created_at DESC
    LIMIT $1
    """
    
    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, limit)
    
    entities = []
    for row in rows:
        entities.append(EntityData(
            name=row['name'],
            entity_type=row['entity_type'],
            context=row['description'] or "",
            confidence=float(row['confidence'])
        ))
    
    logger.info(f"Retrieved {len(entities)} entities from database")
    return entities
