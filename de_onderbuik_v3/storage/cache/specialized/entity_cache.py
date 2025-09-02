"""
Enhanced entity cache with proper invalidation for De Onderbuik v3.

This module provides an enhanced version of the entity cache with proper
invalidation strategies, distributed coordination, and comprehensive
error handling as specified in Phase 6 caching requirements.

Key Features:
- Multi-tier caching with automatic promotion
- Proper invalidation on data updates
- Distributed-safe operations
- Entity relationship tracking
- Comprehensive error handling and logging

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

import structlog

from ..tier_manager import CacheTierManager
from ..key_generator import get_key_generator
from ..invalidator import CacheInvalidator

logger = structlog.get_logger(__name__)


class EntityCache:
    """
    Enhanced entity cache with proper invalidation strategies.
    
    This cache provides intelligent storage and retrieval of entity enrichment
    data with automatic invalidation when related data changes.
    """
    
    def __init__(self, cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize enhanced entity cache.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        self.key_generator = get_key_generator()
        self.invalidator = CacheInvalidator(self.cache)
        self.ttl = 86400  # 24 hours for entity data
        
        self.logger = logger.bind(
            service="entity_cache",
            ttl_hours=self.ttl // 3600
        )
    
    async def get_or_enrich(self, 
                           entity_name: str, 
                           entity_type: str,
                           force_refresh: bool = False) -> Optional[Dict[str, Any]]:
        """
        Get entity data from cache or enrich if missing/stale.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_type: Type of entity (venue, artist, etc.)
        @type entity_type: str
        @param force_refresh: Force refresh even if cached
        @type force_refresh: bool
        @return: Entity enrichment data
        @rtype: Optional[Dict[str, Any]]
        """
        try:
            key = self.key_generator.entity_key(entity_name, entity_type)
            
            # Check cache unless force refresh is requested
            if not force_refresh:
                cached = await self.cache.get(key)
                if cached and self._is_fresh(cached):
                    # Update access tracking for smart TTL
                    await self.invalidator.update_access_stats(key)
                    
                    self.logger.info(
                        "Entity cache hit",
                        entity_name=entity_name,
                        entity_type=entity_type,
                        cached_at=cached.get("cached_at")
                    )
                    
                    return cached["data"]
            
            # Enrich entity data
            enriched = await self._enrich_entity(entity_name, entity_type)
            
            if enriched:
                # Store in cache with metadata
                cache_data = {
                    "data": enriched,
                    "entity_name": entity_name,
                    "entity_type": entity_type,
                    "cached_at": datetime.now().isoformat(),
                    "enriched_at": datetime.now().isoformat(),
                    "access_count": 0,
                    "data_size": len(str(enriched))
                }
                
                # Use smart TTL based on access patterns
                smart_ttl = await self.invalidator.smart_ttl(key, self.ttl)
                await self.cache.set(key, cache_data, ttl=smart_ttl)
                
                # Register dependencies for related entities
                await self._register_entity_dependencies(key, enriched)
                
                self.logger.info(
                    "Entity enriched and cached",
                    entity_name=entity_name,
                    entity_type=entity_type,
                    data_size=len(str(enriched)),
                    ttl_hours=smart_ttl // 3600,
                    force_refresh=force_refresh
                )
                
                return enriched
            else:
                self.logger.warning(
                    "Failed to enrich entity",
                    entity_name=entity_name,
                    entity_type=entity_type
                )
                return None
                
        except Exception as e:
            self.logger.error(
                "Failed to get or enrich entity",
                entity_name=entity_name,
                entity_type=entity_type,
                error=str(e)
            )
            return None
    
    async def store(self, 
                   entity_name: str, 
                   entity_type: str, 
                   enrichment_data: Dict[str, Any]):
        """
        Store entity enrichment data in cache.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_type: Type of entity
        @type entity_type: str
        @param enrichment_data: Enrichment data to store
        @type enrichment_data: Dict[str, Any]
        """
        try:
            key = self.key_generator.entity_key(entity_name, entity_type)
            
            cache_data = {
                "data": enrichment_data,
                "entity_name": entity_name,
                "entity_type": entity_type,
                "cached_at": datetime.now().isoformat(),
                "enriched_at": datetime.now().isoformat(),
                "access_count": 0,
                "data_size": len(str(enrichment_data))
            }
            
            await self.cache.set(key, cache_data, ttl=self.ttl)
            
            # Register dependencies
            await self._register_entity_dependencies(key, enrichment_data)
            
            self.logger.info(
                "Entity data stored",
                entity_name=entity_name,
                entity_type=entity_type,
                data_size=len(str(enrichment_data))
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to store entity data",
                entity_name=entity_name,
                entity_type=entity_type,
                error=str(e)
            )
    
    async def invalidate_entity(self, entity_name: str, entity_type: str):
        """
        Invalidate specific entity and its dependencies.
        
        @param entity_name: Name of the entity to invalidate
        @type entity_name: str
        @param entity_type: Type of entity to invalidate
        @type entity_type: str
        """
        try:
            key = self.key_generator.entity_key(entity_name, entity_type)
            
            await self.invalidator.invalidate(key, cascade=True)
            
            self.logger.info(
                "Entity invalidated",
                entity_name=entity_name,
                entity_type=entity_type
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate entity",
                entity_name=entity_name,
                entity_type=entity_type,
                error=str(e)
            )
    
    async def invalidate_entity_type(self, entity_type: str):
        """
        Invalidate all entities of a specific type.
        
        @param entity_type: Type of entities to invalidate
        @type entity_type: str
        """
        try:
            pattern = f"v1:entities:{entity_type}:*"
            
            await self.invalidator.invalidate_pattern(pattern)
            
            self.logger.info(
                "Entity type invalidated",
                entity_type=entity_type,
                pattern=pattern
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate entity type",
                entity_type=entity_type,
                error=str(e)
            )
    
    async def get_related_entities(self, 
                                  entity_name: str, 
                                  entity_type: str) -> List[Dict[str, Any]]:
        """
        Get entities related to the specified entity.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_type: Type of entity
        @type entity_type: str
        @return: List of related entities
        @rtype: List[Dict[str, Any]]
        """
        try:
            # Get the main entity
            entity_data = await self.get_or_enrich(entity_name, entity_type)
            
            if not entity_data:
                return []
            
            related = []
            
            # Look for related entities in the data
            if "related_venues" in entity_data:
                for venue_name in entity_data["related_venues"]:
                    venue_data = await self.get_or_enrich(venue_name, "venue")
                    if venue_data:
                        related.append({
                            "name": venue_name,
                            "type": "venue",
                            "data": venue_data
                        })
            
            if "related_artists" in entity_data:
                for artist_name in entity_data["related_artists"]:
                    artist_data = await self.get_or_enrich(artist_name, "artist")
                    if artist_data:
                        related.append({
                            "name": artist_name,
                            "type": "artist", 
                            "data": artist_data
                        })
            
            self.logger.debug(
                "Retrieved related entities",
                entity_name=entity_name,
                entity_type=entity_type,
                related_count=len(related)
            )
            
            return related
            
        except Exception as e:
            self.logger.error(
                "Failed to get related entities",
                entity_name=entity_name,
                entity_type=entity_type,
                error=str(e)
            )
            return []
    
    async def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get entity cache statistics.
        
        @return: Cache statistics
        @rtype: Dict[str, Any]
        """
        try:
            # Get info about entity keys
            info = await self.invalidator.get_cache_info("v1:entities:*")
            
            # Get stats by entity type
            entity_types = {}
            if "namespaces" in info:
                for namespace, count in info["namespaces"].items():
                    if namespace.startswith("entities:"):
                        entity_type = namespace.split(":")[-1]
                        entity_types[entity_type] = count
            
            return {
                "total_entities": info.get("total_keys", 0),
                "memory_usage": info.get("total_memory", 0),
                "entity_types": entity_types,
                "ttl_hours": self.ttl // 3600
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to get entity cache stats",
                error=str(e)
            )
            return {"error": str(e)}
    
    def _is_fresh(self, cached_data: Dict[str, Any]) -> bool:
        """
        Check if cached entity data is still fresh.
        
        @param cached_data: Cached entity data
        @type cached_data: Dict[str, Any]
        @return: True if data is fresh
        @rtype: bool
        """
        try:
            cached_at = cached_data.get("cached_at")
            if not cached_at:
                return False
            
            cached_time = datetime.fromisoformat(cached_at.replace('Z', '+00:00'))
            age = datetime.now() - cached_time.replace(tzinfo=None)
            
            return age.total_seconds() < self.ttl
            
        except Exception as e:
            self.logger.warning(
                "Failed to check data freshness",
                error=str(e)
            )
            return False
    
    async def _enrich_entity(self, entity_name: str, entity_type: str) -> Optional[Dict[str, Any]]:
        """
        Enrich entity using the configured enrichment provider.
        
        This is a placeholder that should be replaced with actual entity
        enrichment logic using Tavily, OpenRouter, or another provider.
        
        @param entity_name: Name of the entity to enrich
        @type entity_name: str
        @param entity_type: Type of entity
        @type entity_type: str
        @return: Enriched entity data
        @rtype: Optional[Dict[str, Any]]
        """
        # TODO: Implement actual entity enrichment
        # This is a placeholder that returns dummy enrichment data
        
        self.logger.warning(
            "Using placeholder entity enrichment",
            entity_name=entity_name,
            entity_type=entity_type
        )
        
        # Return dummy enrichment data for now
        return {
            "name": entity_name,
            "type": entity_type,
            "description": f"This is dummy enrichment data for {entity_name}",
            "enriched_at": datetime.now().isoformat(),
            "source": "placeholder",
            "confidence": 0.8,
            "metadata": {
                "dummy": True,
                "enrichment_version": "1.0"
            }
        }
    
    async def _register_entity_dependencies(self, key: str, enrichment_data: Dict[str, Any]):
        """
        Register cache dependencies for related entities.
        
        @param key: Cache key for the main entity
        @type key: str
        @param enrichment_data: Entity enrichment data
        @type enrichment_data: Dict[str, Any]
        """
        try:
            # Register dependencies for related venues
            if "related_venues" in enrichment_data:
                for venue_name in enrichment_data["related_venues"]:
                    venue_key = self.key_generator.entity_key(venue_name, "venue")
                    await self.invalidator.register_dependency(key, venue_key)
            
            # Register dependencies for related artists
            if "related_artists" in enrichment_data:
                for artist_name in enrichment_data["related_artists"]:
                    artist_key = self.key_generator.entity_key(artist_name, "artist")
                    await self.invalidator.register_dependency(key, artist_key)
            
            # Register dependencies for events at this venue
            if enrichment_data.get("type") == "venue":
                events_key = f"v1:search:venue:{enrichment_data['name']}"
                await self.invalidator.register_dependency(key, events_key)
            
        except Exception as e:
            self.logger.warning(
                "Failed to register entity dependencies",
                key=key,
                error=str(e)
            )
    
    async def warm_popular_entities(self, entities: List[Dict[str, str]]):
        """
        Warm cache with popular entities.
        
        @param entities: List of {"name": str, "type": str} dicts
        @type entities: List[Dict[str, str]]
        """
        try:
            self.logger.info(
                "Warming entity cache",
                entity_count=len(entities)
            )
            
            for entity in entities:
                try:
                    name = entity.get("name")
                    entity_type = entity.get("type")
                    
                    if name and entity_type:
                        await self.get_or_enrich(name, entity_type)
                        
                        self.logger.debug(
                            "Warmed entity cache",
                            entity_name=name,
                            entity_type=entity_type
                        )
                    
                except Exception as e:
                    self.logger.warning(
                        "Failed to warm entity",
                        entity=entity,
                        error=str(e)
                    )
            
            self.logger.info(
                "Entity cache warming completed",
                entity_count=len(entities)
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to warm entity cache",
                entity_count=len(entities),
                error=str(e)
            )
