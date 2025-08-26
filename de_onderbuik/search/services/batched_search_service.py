"""
Batched search service with intelligent query optimization and cost control.

This service extends the enhanced search service with smart batching capabilities,
reducing API costs while maintaining enrichment quality through intelligent
query combination and entity grouping.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
import hashlib
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass

from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService
from de_onderbuik.search.core.budget_manager import EnrichmentBudgetManager, BudgetLevel, EntityBudgetTracker
from de_onderbuik.utils.cache_manager import ProgressiveEntityCache
from de_onderbuik.clients.llm.openrouter_client import OpenRouterClient

logger = get_logger(__name__)


@dataclass
class BatchRequest:
    """Represents a batched enrichment request."""
    entities: List[Dict[str, Any]]
    budget_level: BudgetLevel
    batch_id: str
    priority: str = 'medium'


@dataclass
class BatchResult:
    """Results from a batched enrichment operation."""
    batch_id: str
    enriched_entities: Dict[str, Any]
    budget_used: int
    cache_hits: int
    execution_time: float
    cost_savings: float


class BatchedSearchService(EnhancedSearchService):
    """Enhanced search service with intelligent query batching and cost optimization."""
    
    def __init__(self, api_key: str, llm_client: Optional[OpenRouterClient] = None):
        """
        Initialize the batched search service.
        
        Args:
            api_key: Tavily API key
            llm_client: OpenRouter client for LLM services
        """
        super().__init__(api_key, llm_client)
        
        self.budget_manager = EnrichmentBudgetManager()
        self.progressive_cache = ProgressiveEntityCache()
        
        # Batching configuration
        self.batch_config = {
            'max_entities_per_batch': 5,
            'max_concurrent_batches': 3,
            'batch_similarity_threshold': 0.7,
            'cache_preference_threshold': 0.8
        }
        
        # Batching statistics
        self.batch_stats = {
            'batches_processed': 0,
            'entities_batched': 0,
            'queries_saved': 0,
            'total_cost_savings': 0.0,
            'avg_batch_efficiency': 0.0
        }
    
    async def enrich_event_batch(self, event_data: Dict[str, Any]) -> BatchResult:
        """
        Enrich entire event with optimized batching strategy.
        
        Args:
            event_data: Event data containing entities and metadata
            
        Returns:
            BatchResult with enrichment data and performance metrics
        """
        start_time = datetime.now()
        batch_id = f"batch_{int(start_time.timestamp())}_{hashlib.md5(str(event_data).encode()).hexdigest()[:8]}"
        
        logger.info(f"🚀 Starting batched enrichment: {batch_id}")
        
        # Determine budget level and allocate resources
        budget_level = self.budget_manager.determine_budget_level(event_data)
        entities = event_data.get('entities', [])
        
        if not entities:
            logger.warning("No entities found for batch enrichment")
            return BatchResult(
                batch_id=batch_id,
                enriched_entities={},
                budget_used=0,
                cache_hits=0,
                execution_time=0.0,
                cost_savings=0.0
            )
        
        # Check cache for existing enrichments
        cache_results = await self._check_batch_cache(entities, budget_level)
        cached_entities = cache_results['cached_data']
        entities_needing_enrichment = cache_results['needs_enrichment']
        
        logger.info(f"📊 Cache analysis: {len(cached_entities)} hits, {len(entities_needing_enrichment)} need enrichment")
        
        # Create batches for entities that need enrichment
        enrichment_batches = self._create_smart_batches(entities_needing_enrichment, budget_level)
        
        # Process batches with budget tracking
        budget_config = self.budget_manager.BUDGET_LEVELS[budget_level]
        entity_budgets = self.budget_manager.allocate_entity_budgets(entities, budget_level)
        budget_tracker = EntityBudgetTracker(entity_budgets)
        
        fresh_enrichments = {}
        total_budget_used = 0
        
        for batch in enrichment_batches:
            try:
                batch_result = await self._process_enrichment_batch(batch, budget_tracker)
                fresh_enrichments.update(batch_result['entities'])
                total_budget_used += batch_result['budget_used']
                
                # Store fresh enrichments in progressive cache
                await self._cache_batch_results(batch_result['entities'], budget_level.value)
                
            except Exception as e:
                logger.error(f"Batch processing failed: {e}")
                # Create minimal enrichments for failed batch
                for entity in batch.entities:
                    entity_name = entity.get('entity_name', '')
                    fresh_enrichments[entity_name] = self._create_minimal_enrichment(entity)
        
        # Combine cached and fresh results
        all_enrichments = {**cached_entities, **fresh_enrichments}
        
        # Calculate performance metrics
        execution_time = (datetime.now() - start_time).total_seconds()
        cost_savings = self._calculate_cost_savings(len(cached_entities), total_budget_used)
        
        # Update statistics
        self._update_batch_stats(len(entities), len(cached_entities), total_budget_used, cost_savings)
        
        logger.info(f"✅ Batch enrichment complete: {batch_id} in {execution_time:.2f}s")
        
        return BatchResult(
            batch_id=batch_id,
            enriched_entities=all_enrichments,
            budget_used=total_budget_used,
            cache_hits=len(cached_entities),
            execution_time=execution_time,
            cost_savings=cost_savings
        )
    
    async def _check_batch_cache(self, entities: List[Dict], budget_level: BudgetLevel) -> Dict[str, Any]:
        """
        Check progressive cache for existing entity enrichments.
        
        Args:
            entities: List of entities to check
            budget_level: Budget level for enrichment quality
            
        Returns:
            Dictionary with cached data and entities needing enrichment
        """
        cached_data = {}
        needs_enrichment = []
        
        cache_level = self._budget_to_cache_level(budget_level)
        
        for entity in entities:
            entity_name = entity.get('entity_name', '')
            entity_type = entity.get('entity_type', '')
            
            if not entity_name or not entity_type:
                needs_enrichment.append(entity)
                continue
            
            # Try progressive cache lookup
            cached = self.progressive_cache.get_progressive_data(
                entity_name, entity_type, cache_level
            )
            
            if cached and self._is_cache_sufficient(cached, cache_level):
                # Use cached data - format for compatibility
                cached_data[entity_name] = self._format_cached_entity(cached, entity)
                logger.debug(f"💾 Cache hit: {entity_name} at {cache_level} level")
            else:
                # Needs fresh enrichment
                needs_enrichment.append(entity)
                logger.debug(f"🔍 Cache miss: {entity_name}, needs {cache_level} enrichment")
        
        cache_hit_rate = len(cached_data) / len(entities) if entities else 0
        
        return {
            'cached_data': cached_data,
            'needs_enrichment': needs_enrichment,
            'cache_hit_rate': cache_hit_rate
        }
    
    def _create_smart_batches(self, entities: List[Dict], budget_level: BudgetLevel) -> List[BatchRequest]:
        """
        Create optimized batches for efficient query execution.
        
        Args:
            entities: Entities needing enrichment
            budget_level: Budget level configuration
            
        Returns:
            List of optimized batch requests
        """
        if not entities:
            return []
        
        # Group entities by type and similarity for optimal batching
        entity_groups = self._group_entities_by_similarity(entities)
        
        batches = []
        batch_counter = 0
        
        for group_type, group_entities in entity_groups.items():
            # Create batches within each group
            max_per_batch = self.batch_config['max_entities_per_batch']
            
            for i in range(0, len(group_entities), max_per_batch):
                batch_entities = group_entities[i:i + max_per_batch]
                
                batch_id = f"batch_{batch_counter}_{group_type}"
                batch = BatchRequest(
                    entities=batch_entities,
                    budget_level=budget_level,
                    batch_id=batch_id,
                    priority=self._determine_batch_priority(batch_entities)
                )
                
                batches.append(batch)
                batch_counter += 1
        
        # Sort batches by priority (high priority first)
        batches.sort(key=lambda b: {'high': 3, 'medium': 2, 'low': 1}.get(b.priority, 1), reverse=True)
        
        logger.info(f"📦 Created {len(batches)} smart batches from {len(entities)} entities")
        
        return batches
    
    async def _process_enrichment_batch(self, batch: BatchRequest, budget_tracker: EntityBudgetTracker) -> Dict[str, Any]:
        """
        Process a single enrichment batch with budget constraints.
        
        Args:
            batch: Batch request to process
            budget_tracker: Budget tracking for entities
            
        Returns:
            Dictionary with enriched entities and metadata
        """
        logger.info(f"🔄 Processing batch: {batch.batch_id} ({len(batch.entities)} entities)")
        
        # Generate optimized queries for the batch
        batch_queries = await self._build_batch_queries(batch)
        
        # Filter queries based on available budget
        budget_filtered_queries = self._filter_queries_by_budget(batch_queries, batch.entities, budget_tracker)
        
        # Execute queries with rate limiting and error handling
        search_results = await self._execute_batch_queries(budget_filtered_queries)
        
        # Distribute results back to individual entities
        enriched_entities = await self._distribute_batch_results(batch.entities, search_results, budget_tracker)
        
        # Calculate budget used
        budget_used = sum(len(entity.get('searches_performed', [])) for entity in enriched_entities.values())
        
        logger.info(f"✅ Batch {batch.batch_id} complete: {budget_used} searches used")
        
        return {
            'entities': enriched_entities,
            'budget_used': budget_used,
            'queries_executed': len(budget_filtered_queries),
            'batch_efficiency': len(enriched_entities) / max(1, budget_used)
        }
    
    async def _build_batch_queries(self, batch: BatchRequest) -> List[Dict[str, Any]]:
        """
        Build optimized queries for entity batch.
        
        Args:
            batch: Batch request containing entities
            
        Returns:
            List of optimized search queries
        """
        entities = batch.entities
        
        if len(entities) == 1:
            # Single entity - use standard enrichment approach
            entity = entities[0]
            return await self.query_builder.build_enrichment_queries(
                entity['entity_name'], 
                entity['entity_type'],
                enrichment_goals=self._get_goals_for_budget_level(batch.budget_level)
            )
        
        # Multi-entity batch - create optimized combined queries
        queries = []
        entity_type = entities[0]['entity_type']  # Assume same type in batch
        
        if entity_type == 'artist':
            queries.extend(await self._build_artist_batch_queries(entities))
        elif entity_type == 'venue':
            queries.extend(await self._build_venue_batch_queries(entities))
        else:
            # Fallback to individual queries for unknown types
            for entity in entities[:3]:  # Limit to prevent budget overrun
                individual_queries = await self.query_builder.build_enrichment_queries(
                    entity['entity_name'], entity['entity_type']
                )
                queries.extend(individual_queries[:2])  # Limit queries per entity
        
        return queries
    
    async def _build_artist_batch_queries(self, artists: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Build optimized queries for artist batch."""
        artist_names = [a['entity_name'] for a in artists]
        queries = []
        
        # Combined biography query for all artists
        if len(artist_names) <= 3:  # Only batch if manageable
            combined_query = f'"{" ".join(artist_names)}" band music biography genres'
            queries.append({
                'goal': 'batch_biography',
                'query': combined_query,
                'priority': 'high',
                'batch_entities': artist_names
            })
        
        # Individual Spotify queries (most reliable with exact names)
        for artist_name in artist_names[:2]:  # Limit to top 2 for budget control
            queries.append({
                'goal': 'spotify_profile',
                'query': f'"{artist_name}" spotify artist profile',
                'priority': 'medium',
                'target_entity': artist_name
            })
        
        # Combined social media query
        quoted_names = [f'"{name}"' for name in artist_names]
        social_query = f'({" OR ".join(quoted_names)}) instagram youtube social'
        queries.append({
            'goal': 'batch_social',
            'query': social_query,
            'priority': 'low',
            'batch_entities': artist_names
        })
        
        return queries
    
    async def _build_venue_batch_queries(self, venues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Build optimized queries for venue batch."""
        venue_names = [v['entity_name'] for v in venues]
        queries = []
        
        # Check if venues are in same location for combined query
        locations = [v.get('location_hint', '') for v in venues]
        unique_locations = list(set(filter(None, locations)))
        
        if len(unique_locations) == 1 and unique_locations[0]:
            # Same location - can batch effectively
            location = unique_locations[0]
            quoted_venue_names = [f'"{name}"' for name in venue_names]
            combined_query = f'({" OR ".join(quoted_venue_names)}) venue {location} address'
            queries.append({
                'goal': 'batch_venue_info',
                'query': combined_query,
                'priority': 'high',
                'batch_entities': venue_names
            })
        else:
            # Different locations - individual queries
            for venue in venues[:3]:  # Limit for budget
                queries.append({
                    'goal': 'venue_info',
                    'query': f'"{venue["entity_name"]}" venue location address',
                    'priority': 'medium',
                    'target_entity': venue['entity_name']
                })
        
        return queries
    
    def _filter_queries_by_budget(self, queries: List[Dict[str, Any]], entities: List[Dict], 
                                  budget_tracker: EntityBudgetTracker) -> List[Dict[str, Any]]:
        """Filter queries based on available budget."""
        filtered_queries = []
        
        for query in queries:
            # Estimate cost for this query
            if 'batch_entities' in query:
                # Batch query - check if all entities have budget
                batch_entities = query['batch_entities']
                if all(budget_tracker.can_spend(name, 1) for name in batch_entities):
                    filtered_queries.append(query)
            elif 'target_entity' in query:
                # Individual query - check specific entity budget
                entity_name = query['target_entity']
                if budget_tracker.can_spend(entity_name, 1):
                    filtered_queries.append(query)
            else:
                # Generic query - add if any entity has budget
                entity_names = [e['entity_name'] for e in entities]
                if any(budget_tracker.can_spend(name, 1) for name in entity_names):
                    filtered_queries.append(query)
        
        logger.debug(f"📊 Budget filtering: {len(queries)} -> {len(filtered_queries)} queries")
        return filtered_queries
    
    async def _execute_batch_queries(self, queries: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Execute batch queries with rate limiting."""
        if not queries:
            return {}
        
        search_results = {}
        
        # Group queries by priority for execution order
        high_priority = [q for q in queries if q.get('priority') == 'high']
        medium_priority = [q for q in queries if q.get('priority') == 'medium']
        low_priority = [q for q in queries if q.get('priority') == 'low']
        
        # Execute in priority order
        for query_group in [high_priority, medium_priority, low_priority]:
            if query_group:
                group_results = await self._execute_query_group(query_group)
                search_results.update(group_results)
        
        return search_results
    
    async def _execute_query_group(self, query_group: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Execute a group of queries with rate limiting."""
        results = {}
        
        # Execute queries with controlled concurrency
        batch_tasks = []
        for query_info in query_group:
            task = self._execute_single_search(query_info)
            batch_tasks.append(task)
            await asyncio.sleep(0.3)  # Rate limiting
        
        # Gather results
        batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
        
        for query_info, result in zip(query_group, batch_results):
            if isinstance(result, Exception):
                logger.warning(f"Query failed: {query_info['goal']} - {result}")
                results[query_info['goal']] = []
            else:
                results[query_info['goal']] = result or []
        
        return results
    
    async def _distribute_batch_results(self, entities: List[Dict], search_results: Dict[str, List[Dict]], 
                                       budget_tracker: EntityBudgetTracker) -> Dict[str, Any]:
        """Distribute batch search results back to individual entities."""
        enriched_entities = {}
        
        for entity in entities:
            entity_name = entity.get('entity_name', '')
            entity_type = entity.get('entity_type', '')
            
            if not entity_name:
                continue
            
            # Collect relevant search results for this entity
            entity_results = self._extract_entity_results(entity_name, search_results)
            
            # Synthesize results into structured data
            if entity_results:
                enriched_data = await self._synthesize_entity_results(entity_name, entity_type, entity_results)
                searches_used = len(entity_results.get('combined_results', []))
                
                # Track budget usage
                try:
                    budget_tracker.spend_budget(entity_name, searches_used)
                except Exception as e:
                    logger.warning(f"Budget tracking failed for {entity_name}: {e}")
                
                enriched_entities[entity_name] = {
                    'name': entity_name,
                    'original_data': entity,
                    'enriched_data': enriched_data,
                    'confidence': enriched_data.get('confidence', 0.5),
                    'searches_performed': list(entity_results.keys()),
                    'enrichment_timestamp': datetime.now().isoformat(),
                    'enrichment_method': 'batched_search'
                }
            else:
                # No results - create minimal enrichment
                enriched_entities[entity_name] = self._create_minimal_enrichment(entity)
        
        return enriched_entities
    
    def _extract_entity_results(self, entity_name: str, search_results: Dict[str, List[Dict]]) -> Dict[str, List[Dict]]:
        """Extract search results relevant to a specific entity."""
        entity_results = {}
        
        for goal, results in search_results.items():
            relevant_results = []
            
            for result in results:
                # Check if result is relevant to this entity
                title = result.get('title', '').lower()
                content = result.get('content', '').lower()
                url = result.get('url', '').lower()
                
                entity_lower = entity_name.lower()
                
                # Simple relevance check
                if (entity_lower in title or 
                    entity_lower in content or
                    entity_lower.replace(' ', '') in url):
                    relevant_results.append(result)
            
            if relevant_results:
                entity_results[goal] = relevant_results
        
        return entity_results
    
    async def _synthesize_entity_results(self, entity_name: str, entity_type: str, 
                                        entity_results: Dict[str, List[Dict]]) -> Dict[str, Any]:
        """Synthesize search results into structured entity data."""
        # Use existing synthesis logic from parent class
        if entity_type == 'artist':
            return await self._synthesize_artist_results(entity_name, entity_results, {})
        elif entity_type == 'venue':
            return await self._synthesize_venue_results(entity_name, '', entity_results, {})
        else:
            # Generic synthesis
            return {
                'synthesized_data': {
                    'name': entity_name,
                    'entity_type': entity_type,
                    'search_results_count': sum(len(results) for results in entity_results.values())
                },
                'confidence': 0.6
            }
    
    async def _cache_batch_results(self, enriched_entities: Dict[str, Any], cache_level: str) -> None:
        """Cache batch results in progressive cache."""
        for entity_name, entity_data in enriched_entities.items():
            entity_type = entity_data.get('original_data', {}).get('entity_type', 'unknown')
            enrichment_data = entity_data.get('enriched_data', {}).get('synthesized_data', {})
            
            if enrichment_data and entity_name:
                # Prepare data for caching
                cache_data = {
                    'name': entity_name,
                    'entity_type': entity_type,
                    **enrichment_data,
                    'confidence': entity_data.get('confidence', 0.5),
                    'enrichment_needed': False,
                    'batch_enriched': True
                }
                
                success = self.progressive_cache.set_progressive_data(
                    entity_name, entity_type, cache_data, cache_level
                )
                
                if success:
                    logger.debug(f"💾 Cached batch result: {entity_name}")
    
    def _group_entities_by_similarity(self, entities: List[Dict]) -> Dict[str, List[Dict]]:
        """Group entities by type and similarity for optimal batching."""
        groups = {}
        
        for entity in entities:
            entity_type = entity.get('entity_type', 'unknown')
            
            # Create group key based on type and location similarity
            location_hint = entity.get('location_hint', '')
            group_key = f"{entity_type}_{hashlib.md5(location_hint.encode()).hexdigest()[:8]}"
            
            if group_key not in groups:
                groups[group_key] = []
            
            groups[group_key].append(entity)
        
        return groups
    
    def _determine_batch_priority(self, entities: List[Dict]) -> str:
        """Determine priority for a batch based on entity importance."""
        # Simple heuristic: if first entity (likely headliner) is important, batch is high priority
        if entities and entities[0].get('lineup_position', 999) <= 2:
            return 'high'
        elif len(entities) <= 2:  # Small batches get medium priority
            return 'medium'
        else:
            return 'low'
    
    def _budget_to_cache_level(self, budget_level: BudgetLevel) -> str:
        """Convert budget level to cache level."""
        mapping = {
            BudgetLevel.BASIC: 'basic',
            BudgetLevel.STANDARD: 'standard', 
            BudgetLevel.PREMIUM: 'complete'
        }
        return mapping.get(budget_level, 'basic')
    
    def _get_goals_for_budget_level(self, budget_level: BudgetLevel) -> List[str]:
        """Get enrichment goals appropriate for budget level."""
        goals = {
            BudgetLevel.BASIC: ['biography', 'genres'],
            BudgetLevel.STANDARD: ['biography', 'genres', 'spotify', 'social'],
            BudgetLevel.PREMIUM: ['biography', 'genres', 'spotify', 'social', 'popularity', 'discography']
        }
        return goals.get(budget_level, ['biography'])
    
    def _is_cache_sufficient(self, cached_data: Dict[str, Any], requested_level: str) -> bool:
        """Check if cached data is sufficient for requested enrichment level."""
        cache_level = cached_data.get('cache_level', 'basic')
        quality_score = cached_data.get('enrichment_quality_score', 0.0)
        
        # Check if cache level meets request
        level_hierarchy = {'basic': 1, 'standard': 2, 'complete': 3}
        cache_rank = level_hierarchy.get(cache_level, 1)
        requested_rank = level_hierarchy.get(requested_level, 1)
        
        # Require minimum quality score
        min_quality = {'basic': 0.3, 'standard': 0.5, 'complete': 0.7}
        required_quality = min_quality.get(requested_level, 0.3)
        
        return cache_rank >= requested_rank and quality_score >= required_quality
    
    def _format_cached_entity(self, cached_data: Dict[str, Any], original_entity: Dict[str, Any]) -> Dict[str, Any]:
        """Format cached data for compatibility with enrichment pipeline."""
        return {
            'name': cached_data.get('name', ''),
            'original_data': original_entity,
            'enriched_data': {'synthesized_data': cached_data},
            'confidence': cached_data.get('confidence', 0.5),
            'searches_performed': [],
            'enrichment_timestamp': cached_data.get('cached_at'),
            'enrichment_method': 'progressive_cache',
            'cache_hit': True
        }
    
    def _create_minimal_enrichment(self, entity: Dict[str, Any]) -> Dict[str, Any]:
        """Create minimal enrichment when budget is exhausted or processing fails."""
        return {
            'name': entity.get('entity_name', ''),
            'original_data': entity,
            'enrichment_level': 'minimal',
            'enriched_data': {'synthesized_data': {
                'name': entity.get('entity_name', ''),
                'entity_type': entity.get('entity_type', ''),
                'confidence': 0.3
            }},
            'confidence': 0.3,
            'searches_performed': [],
            'budget_exhausted': True,
            'enrichment_timestamp': datetime.now().isoformat(),
            'enrichment_method': 'minimal_fallback'
        }
    
    def _calculate_cost_savings(self, cache_hits: int, budget_used: int) -> float:
        """Calculate estimated cost savings from caching and optimization."""
        # Estimate API cost per search
        cost_per_search = 0.001
        
        # Cost savings from cache hits (searches not performed)
        cache_savings = cache_hits * cost_per_search * 3  # Assume 3 searches saved per cache hit
        
        # Cost savings from batching (estimated 30% reduction in API calls)
        batch_savings = budget_used * cost_per_search * 0.3
        
        return cache_savings + batch_savings
    
    def _update_batch_stats(self, total_entities: int, cache_hits: int, budget_used: int, cost_savings: float) -> None:
        """Update batching statistics."""
        self.batch_stats['batches_processed'] += 1
        self.batch_stats['entities_batched'] += total_entities
        self.batch_stats['total_cost_savings'] += cost_savings
        
        # Calculate efficiency (entities enriched per API call)
        if budget_used > 0:
            efficiency = total_entities / budget_used
            # Update rolling average
            current_avg = self.batch_stats['avg_batch_efficiency']
            batch_count = self.batch_stats['batches_processed']
            self.batch_stats['avg_batch_efficiency'] = (current_avg * (batch_count - 1) + efficiency) / batch_count
    
    def get_batch_statistics(self) -> Dict[str, Any]:
        """Get comprehensive batching statistics."""
        cache_stats = self.progressive_cache.get_cache_efficiency_report()
        
        return {
            'batch_performance': self.batch_stats,
            'cache_performance': cache_stats,
            'budget_stats': self.budget_manager.get_budget_stats(),
            'configuration': self.batch_config
        }