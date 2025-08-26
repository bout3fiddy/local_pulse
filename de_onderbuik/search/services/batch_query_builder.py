"""
Batch query builder for optimized entity enrichment queries.

This module handles building optimized search queries for batched entities.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List, Optional
from de_onderbuik.search.core.budget_manager import BudgetLevel

logger = get_logger(__name__)


class BatchQueryBuilder:
    """Builds optimized queries for entity batches."""
    
    def __init__(self, query_builder):
        """Initialize with a reference to the main query builder."""
        self.query_builder = query_builder
    
    async def build_batch_queries(self, batch_entities: List[Dict[str, Any]], budget_level: BudgetLevel) -> List[Dict[str, Any]]:
        """
        Build optimized queries for entity batch.
        
        Args:
            batch_entities: List of entities in the batch
            budget_level: Budget level configuration
            
        Returns:
            List of optimized search queries
        """
        entities = batch_entities
        
        if len(entities) == 1:
            # Single entity - use standard enrichment approach
            entity = entities[0]
            return await self.query_builder.build_enrichment_queries(
                entity['entity_name'], 
                entity['entity_type'],
                enrichment_goals=self._get_goals_for_budget_level(budget_level)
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
    
    def _get_goals_for_budget_level(self, budget_level: BudgetLevel) -> List[str]:
        """Get enrichment goals appropriate for budget level."""
        goals = {
            BudgetLevel.BASIC: ['biography', 'genres'],
            BudgetLevel.STANDARD: ['biography', 'genres', 'spotify', 'social'],
            BudgetLevel.PREMIUM: ['biography', 'genres', 'spotify', 'social', 'popularity', 'discography']
        }
        return goals.get(budget_level, ['biography'])