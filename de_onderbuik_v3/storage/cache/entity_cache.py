"""
Multi-level entity cache for enrichment data.

This module implements a unified multi-level caching system for entity
enrichments with L1 (memory), L2 (Redis), and L3 (Firestore) caching.

Key Features:
- Three-tier caching architecture
- Automatic cache promotion
- TTL management
- Cache statistics

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from dataclasses import dataclass, asdict

import structlog

# Optional imports
try:
    import redis.asyncio as redis_async
    HAS_REDIS = True
except ImportError:
    HAS_REDIS = False
    redis_async = None

try:
    from google.cloud import firestore
    HAS_FIRESTORE = True
except ImportError:
    HAS_FIRESTORE = False
    firestore = None

logger = structlog.get_logger(__name__)


@dataclass
class CachedEnrichment:
    """
    Represents a cached entity enrichment.
    
    @param key: Cache key for the entity
    @type key: str
    @param entity_name: Name of the entity
    @type entity_name: str
    @param entity_category: Category of the entity
    @type entity_category: str
    @param enrichment: Enrichment text
    @type enrichment: str
    @param created_at: When the enrichment was created
    @type created_at: datetime
    @param ttl_days: Time to live in days
    @type ttl_days: int
    @param age_days: Current age in days
    @type age_days: int
    """
    key: str
    entity_name: str
    entity_category: str
    enrichment: str
    created_at: datetime
    ttl_days: int = 7
    age_days: int = 0
    
    def is_fresh(self) -> bool:
        """
        Check if cache is still valid.
        
        @return: True if cache is fresh
        @rtype: bool
        """
        self.age_days = (datetime.now() - self.created_at).days
        return self.age_days < self.ttl_days
    
    def to_json(self) -> str:
        """
        Serialize for Redis storage.
        
        @return: JSON string
        @rtype: str
        """
        return json.dumps({
            "key": self.key,
            "entity_name": self.entity_name,
            "entity_category": self.entity_category,
            "enrichment": self.enrichment,
            "created_at": self.created_at.isoformat(),
            "ttl_days": self.ttl_days
        })
    
    @classmethod
    def from_json(cls, data: str) -> 'CachedEnrichment':
        """
        Deserialize from Redis.
        
        @param data: JSON string
        @type data: str
        @return: CachedEnrichment instance
        @rtype: CachedEnrichment
        """
        obj = json.loads(data)
        return cls(
            key=obj["key"],
            entity_name=obj["entity_name"],
            entity_category=obj["entity_category"],
            enrichment=obj["enrichment"],
            created_at=datetime.fromisoformat(obj["created_at"]),
            ttl_days=obj["ttl_days"]
        )
    
    def to_dict(self) -> dict:
        """
        Convert to dict for Firestore.
        
        @return: Dictionary representation
        @rtype: dict
        """
        return {
            "key": self.key,
            "entity_name": self.entity_name,
            "entity_category": self.entity_category,
            "enrichment": self.enrichment,
            "created_at": self.created_at,
            "ttl_days": self.ttl_days,
            "updated_at": datetime.now()
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'CachedEnrichment':
        """
        Create from Firestore document.
        
        @param data: Document dictionary
        @type data: dict
        @return: CachedEnrichment instance
        @rtype: CachedEnrichment
        """
        return cls(
            key=data["key"],
            entity_name=data["entity_name"],
            entity_category=data["entity_category"],
            enrichment=data["enrichment"],
            created_at=data["created_at"],
            ttl_days=data["ttl_days"]
        )


class CacheStatistics:
    """
    Track cache performance metrics.
    
    This service tracks cache hits, misses, and stores for monitoring
    cache effectiveness.
    """
    
    def __init__(self):
        """Initialize cache statistics."""
        self.hits = {"memory": 0, "redis": 0, "firestore": 0}
        self.misses = 0
        self.stores = 0
        self.start_time = datetime.now()
        
        self.logger = logger.bind(service="cache_statistics")
    
    async def record_hit(self, level: str):
        """
        Record cache hit at specific level.
        
        @param level: Cache level (memory, redis, firestore)
        @type level: str
        """
        self.hits[level] = self.hits.get(level, 0) + 1
        
        # Log periodically
        total_hits = sum(self.hits.values())
        if (total_hits + self.misses) % 100 == 0:
            self._log_stats()
    
    async def record_miss(self):
        """Record cache miss."""
        self.misses += 1
    
    async def record_store(self):
        """Record cache store operation."""
        self.stores += 1
    
    def _log_stats(self):
        """Log current cache statistics."""
        total_requests = sum(self.hits.values()) + self.misses
        if total_requests == 0:
            return
        
        hit_rate = sum(self.hits.values()) / total_requests * 100
        runtime = (datetime.now() - self.start_time).total_seconds()
        
        self.logger.info(
            "Cache statistics",
            hit_rate=f"{hit_rate:.1f}%",
            memory_hits=self.hits["memory"],
            redis_hits=self.hits.get("redis", 0),
            firestore_hits=self.hits.get("firestore", 0),
            misses=self.misses,
            stores=self.stores,
            runtime_seconds=int(runtime)
        )
    
    def get_stats(self) -> dict:
        """
        Get current statistics.
        
        @return: Statistics dictionary
        @rtype: dict
        """
        total_requests = sum(self.hits.values()) + self.misses
        hit_rate = 0
        if total_requests > 0:
            hit_rate = sum(self.hits.values()) / total_requests * 100
        
        return {
            "hit_rate": hit_rate,
            "hits": self.hits,
            "misses": self.misses,
            "stores": self.stores,
            "total_requests": total_requests
        }


class EntityCache:
    """
    Multi-level cache for entity enrichments.
    
    This service provides a unified caching system with three levels:
    L1 (memory), L2 (Redis), and L3 (Firestore) for entity enrichments.
    """
    
    def __init__(
        self,
        use_redis: bool = False,
        use_firestore: bool = False,
        max_memory_items: int = 1000
    ):
        """
        Initialize entity cache.
        
        @param use_redis: Whether to use Redis for L2 cache
        @type use_redis: bool
        @param use_firestore: Whether to use Firestore for L3 cache
        @type use_firestore: bool
        @param max_memory_items: Maximum items in memory cache
        @type max_memory_items: int
        """
        # L1: In-memory cache
        self.memory_cache = {}
        self.max_memory_items = max_memory_items
        
        # L2: Redis cache
        self.redis = None
        if use_redis and HAS_REDIS:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self.redis = redis_async.from_url(redis_url)
        
        # L3: Firestore cache
        self.firestore = None
        if use_firestore and HAS_FIRESTORE:
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            if project_id:
                self.firestore = firestore.Client(project=project_id)
        
        # Statistics
        self.cache_stats = CacheStatistics()
        
        self.logger = logger.bind(
            service="entity_cache",
            use_redis=use_redis,
            use_firestore=use_firestore
        )
    
    async def get(self, entity_name: str, entity_category: str) -> Optional[CachedEnrichment]:
        """
        Multi-level cache lookup for entity enrichment.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_category: Category of the entity
        @type entity_category: str
        @return: Cached enrichment if found
        @rtype: Optional[CachedEnrichment]
        """
        # Generate cache key
        entity_key = self._generate_key(entity_name, entity_category)
        
        # L1: Memory cache (instant)
        if entity_key in self.memory_cache:
            item = self.memory_cache[entity_key]
            if item.is_fresh():
                await self.cache_stats.record_hit("memory")
                self.logger.debug(
                    "Cache hit (memory)",
                    entity_key=entity_key
                )
                return item
            else:
                # Remove stale entry
                del self.memory_cache[entity_key]
        
        # L2: Redis cache (fast)
        if self.redis:
            try:
                redis_data = await self.redis.get(f"entity:enrichment:{entity_key}")
                if redis_data:
                    item = CachedEnrichment.from_json(redis_data)
                    if item.is_fresh():
                        # Promote to L1
                        self._add_to_memory_cache(entity_key, item)
                        await self.cache_stats.record_hit("redis")
                        self.logger.debug(
                            "Cache hit (Redis)",
                            entity_key=entity_key
                        )
                        return item
            except Exception as e:
                self.logger.error(
                    "Redis cache error",
                    error=str(e),
                    entity_key=entity_key
                )
        
        # L3: Firestore (persistent)
        if self.firestore:
            try:
                doc = self.firestore.collection("entity_cache").document(entity_key).get()
                if doc.exists:
                    item = CachedEnrichment.from_dict(doc.to_dict())
                    if item.is_fresh():
                        # Promote to L1 and L2
                        await self.promote_to_cache(entity_key, item)
                        await self.cache_stats.record_hit("firestore")
                        self.logger.debug(
                            "Cache hit (Firestore)",
                            entity_key=entity_key
                        )
                        return item
            except Exception as e:
                self.logger.error(
                    "Firestore cache error",
                    error=str(e),
                    entity_key=entity_key
                )
        
        await self.cache_stats.record_miss()
        self.logger.debug(
            "Cache miss",
            entity_key=entity_key
        )
        return None
    
    async def store(self, entity_name: str, entity_category: str, enrichment: str):
        """
        Store enrichment in all cache levels.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_category: Category of the entity
        @type entity_category: str
        @param enrichment: Enrichment text to cache
        @type enrichment: str
        """
        entity_key = self._generate_key(entity_name, entity_category)
        
        item = CachedEnrichment(
            key=entity_key,
            entity_name=entity_name,
            entity_category=entity_category,
            enrichment=enrichment,
            created_at=datetime.now(),
            ttl_days=7,  # Refresh weekly
            age_days=0
        )
        
        # Store in L1 (memory)
        self._add_to_memory_cache(entity_key, item)
        
        # Store in L2 (Redis)
        if self.redis:
            try:
                await self.redis.setex(
                    f"entity:enrichment:{entity_key}",
                    86400 * 7,  # 7 day TTL
                    item.to_json()
                )
            except Exception as e:
                self.logger.error(
                    "Failed to store in Redis",
                    error=str(e),
                    entity_key=entity_key
                )
        
        # Store in L3 (Firestore)
        if self.firestore:
            try:
                self.firestore.collection("entity_cache").document(entity_key).set(
                    item.to_dict()
                )
            except Exception as e:
                self.logger.error(
                    "Failed to store in Firestore",
                    error=str(e),
                    entity_key=entity_key
                )
        
        await self.cache_stats.record_store()
        
        self.logger.info(
            "Enrichment cached",
            entity_key=entity_key,
            entity_name=entity_name,
            category=entity_category,
            enrichment_length=len(enrichment)
        )
    
    async def promote_to_cache(self, entity_key: str, item: CachedEnrichment):
        """
        Promote item to higher cache levels.
        
        @param entity_key: Cache key
        @type entity_key: str
        @param item: Cached enrichment to promote
        @type item: CachedEnrichment
        """
        # Promote to memory (L1)
        self._add_to_memory_cache(entity_key, item)
        
        # Promote to Redis (L2)
        if self.redis:
            remaining_ttl = (7 - item.age_days) * 86400
            if remaining_ttl > 0:
                try:
                    await self.redis.setex(
                        f"entity:enrichment:{entity_key}",
                        remaining_ttl,
                        item.to_json()
                    )
                except Exception as e:
                    self.logger.error(
                        "Failed to promote to Redis",
                        error=str(e),
                        entity_key=entity_key
                    )
    
    def _generate_key(self, entity_name: str, entity_category: str) -> str:
        """
        Generate consistent cache key for entity.
        
        @param entity_name: Entity name
        @type entity_name: str
        @param entity_category: Entity category
        @type entity_category: str
        @return: Cache key
        @rtype: str
        """
        # Normalize name and category
        normalized_name = entity_name.lower().strip().replace(" ", "_")
        normalized_category = entity_category.lower()
        
        # Create deterministic key
        return f"{normalized_category}:{normalized_name}"
    
    def _add_to_memory_cache(self, key: str, item: CachedEnrichment):
        """
        Add item to memory cache with LRU eviction.
        
        @param key: Cache key
        @type key: str
        @param item: Item to cache
        @type item: CachedEnrichment
        """
        # Check if we need to evict
        if len(self.memory_cache) >= self.max_memory_items:
            # Simple LRU: remove oldest item
            # In production, use OrderedDict or lru_cache
            oldest_key = next(iter(self.memory_cache))
            del self.memory_cache[oldest_key]
        
        self.memory_cache[key] = item
    
    async def clear_stale(self):
        """Clear all stale entries from cache."""
        # Clear memory cache
        stale_keys = [
            k for k, v in self.memory_cache.items()
            if not v.is_fresh()
        ]
        for key in stale_keys:
            del self.memory_cache[key]
        
        self.logger.info(
            "Cleared stale cache entries",
            memory_cleared=len(stale_keys)
        )
    
    async def get_stats(self) -> dict:
        """
        Get cache statistics.
        
        @return: Cache statistics
        @rtype: dict
        """
        stats = self.cache_stats.get_stats()
        stats["memory_size"] = len(self.memory_cache)
        stats["memory_max"] = self.max_memory_items
        return stats
