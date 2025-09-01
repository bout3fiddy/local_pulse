"""
Multi-tier cache manager for De Onderbuik v3.

This module implements a comprehensive three-tier caching system with
automatic promotion, demotion, and distributed-safe operations as specified
in Phase 6 caching requirements.

Key Features:
- L1: In-memory cache (fastest, smallest)
- L2: Redis cache (fast, medium)  
- L3: Firestore cache (persistent, largest)
- Automatic hot data promotion
- Distributed-safe statistics
- Production-hardened operations

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import json
import time
from datetime import datetime
from typing import Optional, Any, Dict
from cachetools import TTLCache

import structlog
import redis.asyncio as redis
from google.cloud import firestore

from de_onderbuik_v3.core.config.settings import get_settings

logger = structlog.get_logger(__name__)


class DistributedCacheStatistics:
    """
    Distributed cache statistics using Redis for cross-instance metrics.
    
    This class tracks cache performance metrics in a distributed-safe manner
    using Redis as the centralized metrics store with rolling time windows.
    """
    
    def __init__(self, redis_client: redis.Redis):
        """
        Initialize distributed cache statistics.
        
        @param redis_client: Redis client for metrics storage
        @type redis_client: redis.Redis
        """
        self.redis = redis_client
        self.metrics_prefix = "cache:metrics:"
        self.window_size = 3600  # 1 hour rolling window
        self.logger = logger.bind(service="distributed_cache_stats")
    
    async def record_hit(self, cache_tier: str, latency_ms: float):
        """
        Record cache hit in distributed store with atomic operations.
        
        @param cache_tier: Cache tier (L1, L2, L3)
        @type cache_tier: str
        @param latency_ms: Operation latency in milliseconds
        @type latency_ms: float
        """
        current_time = int(time.time())
        window_key = current_time // self.window_size
        
        # Use Redis HINCRBY for atomic counter increment
        metrics_key = f"{self.metrics_prefix}{window_key}:{cache_tier}"
        
        try:
            pipeline = self.redis.pipeline()
            pipeline.hincrby(metrics_key, "hits", 1)
            pipeline.hincrbyfloat(metrics_key, "latency_sum", latency_ms)
            pipeline.expire(metrics_key, self.window_size * 2)  # Keep 2 windows
            await pipeline.execute()
        except Exception as e:
            self.logger.warning(
                "Failed to record cache hit",
                error=str(e),
                cache_tier=cache_tier,
                latency_ms=latency_ms
            )
    
    async def record_miss(self, latency_ms: float):
        """
        Record cache miss in distributed store.
        
        @param latency_ms: Operation latency in milliseconds
        @type latency_ms: float
        """
        current_time = int(time.time())
        window_key = current_time // self.window_size
        
        metrics_key = f"{self.metrics_prefix}{window_key}:overall"
        
        try:
            pipeline = self.redis.pipeline()
            pipeline.hincrby(metrics_key, "misses", 1)
            pipeline.hincrbyfloat(metrics_key, "latency_sum", latency_ms)
            pipeline.expire(metrics_key, self.window_size * 2)
            await pipeline.execute()
        except Exception as e:
            self.logger.warning(
                "Failed to record cache miss",
                error=str(e),
                latency_ms=latency_ms
            )
    
    async def get_metrics(self) -> Dict:
        """
        Calculate cache metrics from distributed store using SCAN.
        
        @return: Cache metrics by tier
        @rtype: Dict
        """
        current_time = int(time.time())
        window_key = current_time // self.window_size
        
        metrics = {}
        
        # Use SCAN for production-safe pattern matching (NEVER KEYS)
        cursor = 0
        pattern = f"{self.metrics_prefix}{window_key}:*"
        
        try:
            while True:
                cursor, keys = await self.redis.scan(
                    cursor,
                    match=pattern,
                    count=100
                )
                
                for key in keys:
                    # Extract tier name from key
                    tier = key.split(":")[-1]
                    
                    # Get metrics for this tier
                    stats = await self.redis.hgetall(key)
                    
                    if stats:
                        hits = int(stats.get("hits", 0))
                        misses = int(stats.get("misses", 0))
                        latency_sum = float(stats.get("latency_sum", 0))
                        total_requests = hits + misses
                        
                        if total_requests > 0:
                            metrics[tier] = {
                                "hit_rate": hits / total_requests,
                                "miss_rate": misses / total_requests,
                                "avg_latency_ms": latency_sum / total_requests,
                                "total_requests": total_requests
                            }
                
                if cursor == 0:
                    break
        except Exception as e:
            self.logger.error(
                "Failed to get cache metrics",
                error=str(e),
                pattern=pattern
            )
        
        return metrics


class CacheTierManager:
    """
    Multi-tier cache manager with automatic promotion and distributed coordination.
    
    This class implements a three-tier caching system:
    - L1: In-memory cache (TTLCache) - fastest, smallest capacity
    - L2: Redis cache - fast, medium capacity
    - L3: Firestore cache - persistent, largest capacity
    
    Features automatic hot data promotion and distributed-safe operations.
    """
    
    def __init__(self):
        """Initialize multi-tier cache manager with all three tiers."""
        settings = get_settings()
        
        # L1: In-memory cache (fastest, smallest)
        self.memory_cache = TTLCache(
            maxsize=settings.memory_cache_size,
            ttl=300  # 5 minutes
        )
        
        # L2: Redis cache (fast, medium)
        redis_config = settings.get_redis_config()
        if "url" in redis_config:
            self.redis_cache = redis.from_url(redis_config["url"])
        else:
            self.redis_cache = redis.Redis(**redis_config)
        
        # L3: Firestore cache collection (persistent, largest)
        if settings.google_cloud_project:
            self.firestore_cache = firestore.Client(
                project=settings.google_cloud_project
            )
        else:
            self.firestore_cache = None
            logger.warning("Firestore not configured - L3 cache disabled")
        
        # Cache statistics (distributed-safe)
        self.stats = DistributedCacheStatistics(self.redis_cache)
        
        self.logger = logger.bind(
            service="cache_tier_manager",
            memory_cache_size=settings.memory_cache_size,
            has_firestore=self.firestore_cache is not None
        )
    
    async def get(self, key: str, cache_type: str = "all") -> Optional[Any]:
        """
        Retrieve from cache with automatic promotion.
        
        @param key: Cache key to retrieve
        @type key: str
        @param cache_type: Cache tier to check ("all", "memory", "redis", "firestore")
        @type cache_type: str
        @return: Cached value if found
        @rtype: Optional[Any]
        """
        start_time = time.time()
        
        # L1: Check memory first
        if cache_type in ["all", "memory"]:
            value = self.memory_cache.get(key)
            if value is not None:
                await self.stats.record_hit("L1", (time.time() - start_time) * 1000)
                self.logger.debug(
                    "Cache hit L1",
                    key=key,
                    latency_ms=(time.time() - start_time) * 1000
                )
                return value
        
        # L2: Check Redis
        if cache_type in ["all", "redis"]:
            try:
                value = await self.redis_cache.get(key)
                if value:
                    parsed_value = json.loads(value)
                    # Promote to L1
                    self.memory_cache[key] = parsed_value
                    await self.stats.record_hit("L2", (time.time() - start_time) * 1000)
                    self.logger.debug(
                        "Cache hit L2",
                        key=key,
                        latency_ms=(time.time() - start_time) * 1000
                    )
                    return parsed_value
            except Exception as e:
                self.logger.warning(
                    "Redis cache error during get",
                    key=key,
                    error=str(e)
                )
        
        # L3: Check Firestore
        if cache_type in ["all", "firestore"] and self.firestore_cache:
            try:
                doc_ref = self.firestore_cache.collection("cache").document(key)
                doc = doc_ref.get()  # Firestore sync client, not async
                
                if doc.exists and self._is_valid(doc.to_dict()):
                    doc_data = doc.to_dict()
                    value = doc_data["value"]
                    
                    # Promote to L1 and L2
                    await self._promote_to_upper_tiers(key, value, doc_data)
                    await self.stats.record_hit("L3", (time.time() - start_time) * 1000)
                    self.logger.debug(
                        "Cache hit L3",
                        key=key,
                        latency_ms=(time.time() - start_time) * 1000
                    )
                    return value
            except Exception as e:
                self.logger.warning(
                    "Firestore cache error during get",
                    key=key,
                    error=str(e)
                )
        
        await self.stats.record_miss((time.time() - start_time) * 1000)
        self.logger.debug(
            "Cache miss",
            key=key,
            latency_ms=(time.time() - start_time) * 1000
        )
        return None
    
    async def set(self, key: str, value: Any, ttl: int = 3600):
        """
        Store in appropriate cache tiers based on value size.
        
        @param key: Cache key
        @type key: str
        @param value: Value to cache
        @type value: Any
        @param ttl: Time to live in seconds
        @type ttl: int
        """
        try:
            # Determine which tiers based on value size and importance
            serialized_value = json.dumps(value)
            size = len(serialized_value)
            
            # L1: Small, frequently accessed items
            if size < 10240:  # 10KB
                self.memory_cache[key] = value
                self.logger.debug(
                    "Stored in L1 cache",
                    key=key,
                    size_bytes=size
                )
            
            # L2: Medium items
            if size < 1048576:  # 1MB
                try:
                    await self.redis_cache.setex(
                        key,
                        ttl,
                        serialized_value
                    )
                    self.logger.debug(
                        "Stored in L2 cache",
                        key=key,
                        size_bytes=size,
                        ttl=ttl
                    )
                except Exception as e:
                    self.logger.warning(
                        "Failed to store in Redis",
                        key=key,
                        error=str(e)
                    )
            
            # L3: Everything (persistent)
            if self.firestore_cache:
                try:
                    doc_data = {
                        "value": value,
                        "created_at": datetime.now(),
                        "ttl": ttl,
                        "size": size,
                        "access_count": 0
                    }
                    
                    self.firestore_cache.collection("cache").document(key).set(doc_data)
                    self.logger.debug(
                        "Stored in L3 cache",
                        key=key,
                        size_bytes=size,
                        ttl=ttl
                    )
                except Exception as e:
                    self.logger.warning(
                        "Failed to store in Firestore",
                        key=key,
                        error=str(e)
                    )
        except Exception as e:
            self.logger.error(
                "Failed to serialize value for caching",
                key=key,
                error=str(e)
            )
    
    async def _promote_to_upper_tiers(self, key: str, value: Any, doc: Dict):
        """
        Promote hot data to faster tiers using optimized logic.
        
        @param key: Cache key
        @type key: str
        @param value: Value to promote
        @type value: Any
        @param doc: Firestore document data
        @type doc: Dict
        """
        try:
            # Atomically increment and get the NEW access count
            if self.firestore_cache:
                doc_ref = self.firestore_cache.collection("cache").document(key)
                doc_ref.update({
                    "access_count": firestore.Increment(1),
                    "last_accessed": datetime.now()
                })
            
            # Use the pre-increment value for promotion decisions
            current_access_count = doc.get("access_count", 0)
            
            # Promote based on access patterns using known count
            if current_access_count >= 10:
                # Hot item - promote to Redis
                try:
                    await self.redis_cache.setex(key, 3600, json.dumps(value))
                    self.logger.debug(
                        "Promoted to L2 cache",
                        key=key,
                        access_count=current_access_count
                    )
                except Exception as e:
                    self.logger.warning(
                        "Failed to promote to Redis",
                        key=key,
                        error=str(e)
                    )
            
            if current_access_count >= 50:
                # Very hot - promote to memory
                self.memory_cache[key] = value
                self.logger.debug(
                    "Promoted to L1 cache",
                    key=key,
                    access_count=current_access_count
                )
        except Exception as e:
            self.logger.warning(
                "Failed to promote to upper tiers",
                key=key,
                error=str(e)
            )
    
    def _is_valid(self, doc: Dict) -> bool:
        """
        Check if Firestore document is still valid based on TTL.
        
        @param doc: Firestore document data
        @type doc: Dict
        @return: True if document is still valid
        @rtype: bool
        """
        if not doc:
            return False
        
        created_at = doc.get("created_at")
        ttl = doc.get("ttl", 3600)
        
        if not created_at:
            return False
        
        # Handle both datetime objects and timestamps
        if isinstance(created_at, datetime):
            age_seconds = (datetime.now() - created_at).total_seconds()
        else:
            # Assume it's a timestamp
            age_seconds = time.time() - created_at
        
        return age_seconds < ttl
    
    async def close(self):
        """Close all cache connections gracefully."""
        try:
            await self.redis_cache.close()
            self.logger.info("Cache connections closed")
        except Exception as e:
            self.logger.warning(
                "Error closing cache connections",
                error=str(e)
            )
