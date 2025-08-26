"""
Batch cache management for efficient entity caching.

This module handles all caching logic for batched enrichment operations.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List, Optional
from de_onderbuik.search.core.budget_manager import BudgetLevel
from de_onderbuik.utils.cache_manager import ProgressiveEntityCache

logger = get_logger(__name__)


class BatchCacheManager:
    """Manages caching operations for batched entity enrichment."""
    
    def __init__(self):
        """Initialize the batch cache manager."""
        self.progressive_cache = ProgressiveEntityCache()
    
    async def check_batch_cache(self, entities: List[Dict], budget_level: BudgetLevel) -> Dict[str, Any]:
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
    
    async def cache_batch_results(self, enriched_entities: Dict[str, Any], cache_level: str) -> None:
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
    
    def _budget_to_cache_level(self, budget_level: BudgetLevel) -> str:
        """Convert budget level to cache level."""
        mapping = {
            BudgetLevel.BASIC: 'basic',
            BudgetLevel.STANDARD: 'standard', 
            BudgetLevel.PREMIUM: 'complete'
        }
        return mapping.get(budget_level, 'basic')
    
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