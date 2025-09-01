"""
Cache warmer with distributed coordination for De Onderbuik v3.

This module implements proactive cache warming for predictable access patterns
with distributed coordination to prevent duplicate warming operations across
multiple application instances.

Key Features:
- Distributed coordination using Redis locks
- Predictive warming based on usage patterns
- Startup cache warming for critical data
- Time-based warming for predictable patterns
- Comprehensive error handling and logging

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import asyncio

import structlog

from ..tier_manager import CacheTierManager
from ..specialized.embedding_cache import EmbeddingCache
from ..specialized.search_cache import SearchResultCache
from ..specialized.entity_cache import EntityCache
from .lock_manager import DistributedLockManager, LockContext

logger = structlog.get_logger(__name__)


class CacheWarmer:
    """
    Cache warmer with distributed coordination and predictive warming.
    
    This class implements proactive cache warming for predictable access patterns
    with distributed coordination to prevent duplicate work across instances.
    """
    
    def __init__(self, 
                 cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize cache warmer with distributed coordination.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        self.lock_manager = DistributedLockManager()
        
        # Initialize specialized caches
        self.embedding_cache = EmbeddingCache(self.cache)
        self.search_cache = SearchResultCache(self.cache)
        self.entity_cache = EntityCache(self.cache)
        
        self.logger = logger.bind(service="cache_warmer")
    
    async def warm_on_startup(self) -> bool:
        """
        Warm critical caches on system startup with distributed coordination.
        
        @return: True if warming was performed by this instance
        @rtype: bool
        """
        try:
            # Try to acquire lock to prevent duplicate warming
            async with LockContext(
                self.lock_manager, 
                "startup_warming",
                ttl=600,  # 10 minutes for startup warming
                instance_id=f"startup_{datetime.now().isoformat()}"
            ) as acquired:
                
                if not acquired:
                    self.logger.info("Another instance is warming cache, skipping...")
                    return False
                
                self.logger.info("Starting cache warming on startup...")
                
                # Warm popular venues
                await self._warm_popular_venues()
                
                # Warm recent contexts
                await self._warm_recent_contexts()
                
                # Pre-generate embeddings for common queries
                await self._warm_common_embeddings()
                
                # Warm popular search queries
                await self._warm_popular_searches()
                
                self.logger.info("Cache warming on startup completed")
                return True
                
        except Exception as e:
            self.logger.error(
                "Failed to warm cache on startup",
                error=str(e)
            )
            return False
    
    async def predictive_warming(self, user_behavior: Dict[str, Any]) -> bool:
        """
        Warm cache based on predicted user needs.
        
        @param user_behavior: User behavior data for predictions
        @type user_behavior: Dict[str, Any]
        @return: True if warming was performed
        @rtype: bool
        """
        try:
            warming_tasks = []
            
            # Time-based warming (e.g., Friday afternoon for weekend events)
            if self._is_weekend_prep_time():
                warming_tasks.append(self._warm_weekend_events())
            
            # Location-based warming
            if user_behavior.get("city"):
                warming_tasks.append(
                    self._warm_city_events(user_behavior["city"])
                )
            
            # Interest-based warming
            if user_behavior.get("interests"):
                warming_tasks.append(
                    self._warm_interest_based_content(user_behavior["interests"])
                )
            
            # Execute all warming tasks concurrently
            if warming_tasks:
                await asyncio.gather(*warming_tasks, return_exceptions=True)
                
                self.logger.info(
                    "Predictive warming completed",
                    task_count=len(warming_tasks),
                    user_city=user_behavior.get("city"),
                    user_interests=len(user_behavior.get("interests", []))
                )
                return True
            
            return False
            
        except Exception as e:
            self.logger.error(
                "Failed to perform predictive warming",
                error=str(e)
            )
            return False
    
    async def warm_popular_items(self) -> bool:
        """
        Warm popular items with distributed lock coordination.
        
        @return: True if warming was performed by this instance
        @rtype: bool
        """
        try:
            async with LockContext(
                self.lock_manager,
                "popular_items_warming",
                ttl=300,  # 5 minutes
                instance_id=f"popular_{datetime.now().isoformat()}"
            ) as acquired:
                
                if not acquired:
                    self.logger.debug("Another instance is warming popular items")
                    return False
                
                self.logger.info("Starting popular items warming...")
                
                # Warm popular entities
                popular_entities = await self._get_popular_entities()
                if popular_entities:
                    await self.entity_cache.warm_popular_entities(popular_entities)
                
                # Warm trending searches
                trending_queries = await self._get_trending_queries()
                if trending_queries:
                    await self.search_cache.warm_popular_queries(trending_queries)
                
                self.logger.info(
                    "Popular items warming completed",
                    entities_warmed=len(popular_entities),
                    queries_warmed=len(trending_queries)
                )
                return True
                
        except Exception as e:
            self.logger.error(
                "Failed to warm popular items",
                error=str(e)
            )
            return False
    
    async def warm_weekend_events(self) -> bool:
        """
        Warm weekend events cache (typically run on Friday).
        
        @return: True if warming was performed
        @rtype: bool
        """
        try:
            async with LockContext(
                self.lock_manager,
                "weekend_events_warming",
                ttl=600,  # 10 minutes
                instance_id=f"weekend_{datetime.now().isoformat()}"
            ) as acquired:
                
                if not acquired:
                    self.logger.debug("Another instance is warming weekend events")
                    return False
                
                self.logger.info("Starting weekend events warming...")
                
                weekend_events = await self._get_weekend_events()
                
                # Warm entity data for weekend event venues and artists
                for event in weekend_events:
                    if event.get("venue"):
                        await self.entity_cache.get_or_enrich(
                            event["venue"], 
                            "venue"
                        )
                    
                    if event.get("artists"):
                        for artist in event["artists"]:
                            await self.entity_cache.get_or_enrich(
                                artist,
                                "artist"
                            )
                
                # Warm search results for weekend-related queries
                weekend_queries = [
                    "events this weekend",
                    "weekend concerts",
                    "saturday events",
                    "sunday events"
                ]
                
                await self.search_cache.warm_popular_queries(weekend_queries)
                
                self.logger.info(
                    "Weekend events warming completed",
                    events_processed=len(weekend_events),
                    queries_warmed=len(weekend_queries)
                )
                return True
                
        except Exception as e:
            self.logger.error(
                "Failed to warm weekend events",
                error=str(e)
            )
            return False
    
    async def _warm_popular_venues(self):
        """Warm cache with popular venues."""
        try:
            venues = await self._get_popular_venues(limit=50)
            
            for venue in venues:
                await self.entity_cache.get_or_enrich(
                    venue["name"],
                    "venue"
                )
            
            self.logger.info(
                "Popular venues warmed",
                venue_count=len(venues)
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm popular venues",
                error=str(e)
            )
    
    async def _warm_recent_contexts(self):
        """Warm cache with recent contexts."""
        try:
            recent_contexts = await self._get_recent_contexts(hours=24)
            
            # This would typically involve caching context documents
            # For now, just log the intent
            self.logger.info(
                "Recent contexts warmed",
                context_count=len(recent_contexts)
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm recent contexts",
                error=str(e)
            )
    
    async def _warm_common_embeddings(self):
        """Pre-generate embeddings for common queries."""
        try:
            common_queries = [
                "events this weekend",
                "concerts in Amsterdam",
                "free events",
                "jazz music",
                "electronic music",
                "rock concerts",
                "classical music",
                "theater shows",
                "comedy shows",
                "food festivals"
            ]
            
            await self.embedding_cache.warm_common_texts(common_queries)
            
            self.logger.info(
                "Common embeddings warmed",
                query_count=len(common_queries)
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm common embeddings",
                error=str(e)
            )
    
    async def _warm_popular_searches(self):
        """Warm popular search queries."""
        try:
            popular_queries = [
                "events tonight",
                "concerts this week",
                "live music",
                "weekend events",
                "free events"
            ]
            
            await self.search_cache.warm_popular_queries(popular_queries)
            
            self.logger.info(
                "Popular searches warmed",
                query_count=len(popular_queries)
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm popular searches",
                error=str(e)
            )
    
    async def _warm_weekend_events(self):
        """Warm weekend events data."""
        try:
            weekend_events = await self._get_weekend_events()
            
            # Pre-cache weekend event searches
            weekend_queries = [
                "events this weekend",
                "saturday events",
                "sunday events"
            ]
            
            for query in weekend_queries:
                await self.search_cache.get_or_search(query)
            
            self.logger.info(
                "Weekend events warmed",
                event_count=len(weekend_events),
                query_count=len(weekend_queries)
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm weekend events",
                error=str(e)
            )
    
    async def _warm_city_events(self, city: str):
        """Warm events for a specific city."""
        try:
            city_queries = [
                f"events in {city}",
                f"concerts in {city}",
                f"{city} nightlife"
            ]
            
            for query in city_queries:
                await self.search_cache.get_or_search(query)
            
            self.logger.info(
                "City events warmed",
                city=city,
                query_count=len(city_queries)
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm city events",
                city=city,
                error=str(e)
            )
    
    async def _warm_interest_based_content(self, interests: List[str]):
        """Warm content based on user interests."""
        try:
            warmed_count = 0
            
            for interest in interests:
                # Generate interest-based queries
                queries = [
                    f"{interest} events",
                    f"{interest} concerts",
                    f"{interest} shows"
                ]
                
                for query in queries:
                    await self.search_cache.get_or_search(query)
                    warmed_count += 1
            
            self.logger.info(
                "Interest-based content warmed",
                interests=interests,
                queries_warmed=warmed_count
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to warm interest-based content",
                interests=interests,
                error=str(e)
            )
    
    def _is_weekend_prep_time(self) -> bool:
        """Check if it's time to prepare for weekend (Friday afternoon)."""
        now = datetime.now()
        return now.weekday() == 4 and now.hour >= 15  # Friday after 3 PM
    
    async def _get_popular_venues(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get list of popular venues (placeholder implementation)."""
        # TODO: Implement actual popular venue retrieval
        return [
            {"name": "Concertgebouw", "type": "venue"},
            {"name": "Paradiso", "type": "venue"},
            {"name": "Melkweg", "type": "venue"}
        ][:limit]
    
    async def _get_recent_contexts(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent contexts (placeholder implementation)."""
        # TODO: Implement actual recent context retrieval
        return []
    
    async def _get_weekend_events(self) -> List[Dict[str, Any]]:
        """Get weekend events (placeholder implementation)."""
        # TODO: Implement actual weekend event retrieval
        return [
            {
                "name": "Weekend Concert",
                "venue": "Concertgebouw",
                "artists": ["Artist 1", "Artist 2"]
            }
        ]
    
    async def _get_popular_entities(self) -> List[Dict[str, str]]:
        """Get popular entities for warming."""
        # TODO: Implement actual popular entity retrieval
        return [
            {"name": "Concertgebouw", "type": "venue"},
            {"name": "Paradiso", "type": "venue"},
            {"name": "John Doe", "type": "artist"}
        ]
    
    async def _get_trending_queries(self) -> List[str]:
        """Get trending search queries."""
        # TODO: Implement actual trending query retrieval
        return [
            "live music tonight",
            "weekend concerts",
            "jazz events"
        ]
    
    async def get_warming_stats(self) -> Dict[str, Any]:
        """
        Get cache warming statistics.
        
        @return: Warming statistics
        @rtype: Dict[str, Any]
        """
        try:
            # Get active locks
            active_locks = await self.lock_manager.list_active_locks()
            
            # Get cache stats from specialized caches
            embedding_stats = await self.embedding_cache.get_cache_stats()
            search_stats = await self.search_cache.get_cache_stats()
            entity_stats = await self.entity_cache.get_cache_stats()
            
            return {
                "active_warming_tasks": len(active_locks),
                "active_locks": active_locks,
                "cache_stats": {
                    "embeddings": embedding_stats,
                    "search": search_stats,
                    "entities": entity_stats
                }
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to get warming stats",
                error=str(e)
            )
            return {"error": str(e)}
    
    async def close(self):
        """Close all connections gracefully."""
        try:
            await self.lock_manager.close()
            await self.cache.close()
            self.logger.info("Cache warmer connections closed")
        except Exception as e:
            self.logger.warning(
                "Error closing cache warmer connections",
                error=str(e)
            )
