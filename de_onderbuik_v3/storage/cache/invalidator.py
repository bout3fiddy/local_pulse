"""
SCAN-based cache invalidation for De Onderbuik v3.

This module implements production-safe cache invalidation using Redis SCAN
command instead of KEYS, with distributed dependency tracking and cascading
invalidation as specified in Phase 6 caching requirements.

Key Features:
- SCAN-based pattern matching (NEVER uses KEYS)
- Distributed dependency tracking via Redis Sets
- Cascading invalidation with cycle prevention
- Smart TTL adjustment based on access patterns
- Production-safe batch operations

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import List, Dict, Optional
from datetime import datetime

import structlog
import redis.asyncio as redis
from google.cloud import firestore

from de_onderbuik_v3.core.config.settings import get_settings
from .tier_manager import CacheTierManager

logger = structlog.get_logger(__name__)


class CacheInvalidator:
    """
    Production-safe cache invalidation with distributed dependency tracking.
    
    This class implements smart invalidation with cascading and TTL strategies
    using distributed-safe dependency tracking. CRITICAL: Never uses Redis KEYS
    command - always uses SCAN for pattern matching.
    """
    
    def __init__(self, cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize cache invalidator.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        settings = get_settings()
        
        # Redis client for dependency tracking
        redis_config = settings.get_redis_config()
        if "url" in redis_config:
            self.redis_cache = redis.from_url(redis_config["url"])
        else:
            self.redis_cache = redis.Redis(**redis_config)
        
        # Dependency tracking in Redis for distributed safety
        self.dependency_prefix = "cache:deps:"
        self.stats_prefix = "cache:stats:"
        
        self.logger = logger.bind(service="cache_invalidator")
    
    async def register_dependency(self, key: str, depends_on: str):
        """
        Register cache dependency in distributed store.
        
        @param key: Cache key that depends on another
        @type key: str
        @param depends_on: Key that this cache depends on
        @type depends_on: str
        """
        try:
            # Use Redis Sets to track dependencies
            dep_key = f"{self.dependency_prefix}{depends_on}"
            await self.redis_cache.sadd(dep_key, key)
            
            # Set TTL on dependency tracking to auto-cleanup
            await self.redis_cache.expire(dep_key, 86400)  # 24 hours
            
            self.logger.debug(
                "Registered cache dependency",
                key=key,
                depends_on=depends_on
            )
        except Exception as e:
            self.logger.warning(
                "Failed to register cache dependency",
                key=key,
                depends_on=depends_on,
                error=str(e)
            )
    
    async def get_dependencies(self, key: str) -> List[str]:
        """
        Get all dependent keys from distributed store.
        
        @param key: Key to get dependencies for
        @type key: str
        @return: List of dependent cache keys
        @rtype: List[str]
        """
        try:
            dep_key = f"{self.dependency_prefix}{key}"
            dependencies = await self.redis_cache.smembers(dep_key)
            return list(dependencies) if dependencies else []
        except Exception as e:
            self.logger.warning(
                "Failed to get cache dependencies",
                key=key,
                error=str(e)
            )
            return []
    
    async def invalidate(self, key: str, cascade: bool = True):
        """
        Invalidate cache entry and dependencies with cycle prevention.
        
        @param key: Cache key to invalidate
        @type key: str
        @param cascade: Whether to cascade to dependent caches
        @type cascade: bool
        """
        try:
            # Remove from all tiers
            await self._invalidate_all_tiers(key)
            
            self.logger.info(
                "Cache key invalidated",
                key=key,
                cascade=cascade
            )
            
            # Cascade to dependent caches with cycle prevention
            if cascade:
                dependent_keys = await self.get_dependencies(key)
                
                if dependent_keys:
                    self.logger.debug(
                        "Cascading invalidation",
                        key=key,
                        dependent_count=len(dependent_keys)
                    )
                    
                    for dep_key in dependent_keys:
                        # Prevent infinite recursion
                        await self.invalidate(dep_key, cascade=False)
            
            # Clean up dependency tracking
            dep_key = f"{self.dependency_prefix}{key}"
            await self.redis_cache.delete(dep_key)
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate cache key",
                key=key,
                error=str(e)
            )
    
    async def invalidate_pattern(self, pattern: str):
        """
        Invalidate all keys matching pattern using SCAN (production-safe).
        CRITICAL: Never uses KEYS command - always uses SCAN for production safety.
        
        @param pattern: Pattern to match (e.g., "v1:embeddings:*")
        @type pattern: str
        """
        try:
            invalidated_count = 0
            
            # Use SCAN for non-blocking, production-safe iteration
            cursor = 0
            batch_size = 100
            
            self.logger.info(
                "Starting pattern invalidation",
                pattern=pattern,
                batch_size=batch_size
            )
            
            while True:
                cursor, keys = await self.redis_cache.scan(
                    cursor,
                    match=pattern,
                    count=batch_size
                )
                
                # Process batch of keys
                if keys:
                    # Use pipeline for efficient batch deletion
                    pipeline = self.redis_cache.pipeline()
                    for key in keys:
                        pipeline.delete(key)
                    await pipeline.execute()
                    
                    # Also invalidate from other tiers
                    for key in keys:
                        await self._invalidate_all_tiers(key, skip_redis=True)
                    
                    invalidated_count += len(keys)
                    
                    self.logger.debug(
                        "Invalidated batch",
                        batch_size=len(keys),
                        total_invalidated=invalidated_count
                    )
                
                # Check if iteration is complete
                if cursor == 0:
                    break
            
            self.logger.info(
                "Pattern invalidation completed",
                pattern=pattern,
                total_invalidated=invalidated_count
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate pattern",
                pattern=pattern,
                error=str(e)
            )
    
    async def invalidate_namespace(self, namespace: str):
        """
        Invalidate entire namespace using SCAN.
        
        @param namespace: Namespace to invalidate (e.g., "embeddings")
        @type namespace: str
        """
        # Use the cache manager's version for consistency
        pattern = f"v1:{namespace}:*"
        
        self.logger.info(
            "Invalidating namespace",
            namespace=namespace,
            pattern=pattern
        )
        
        await self.invalidate_pattern(pattern)
    
    async def invalidate_operation(self, namespace: str, operation: str):
        """
        Invalidate specific operation within a namespace.
        
        @param namespace: Cache namespace
        @type namespace: str
        @param operation: Operation to invalidate
        @type operation: str
        """
        pattern = f"v1:{namespace}:{operation}:*"
        
        self.logger.info(
            "Invalidating operation",
            namespace=namespace,
            operation=operation,
            pattern=pattern
        )
        
        await self.invalidate_pattern(pattern)
    
    async def _invalidate_all_tiers(self, key: str, skip_redis: bool = False):
        """
        Remove key from all cache tiers.
        
        @param key: Cache key to remove
        @type key: str
        @param skip_redis: Whether to skip Redis deletion
        @type skip_redis: bool
        """
        try:
            # L1: Memory cache (instance-local)
            if hasattr(self.cache, 'memory_cache') and key in self.cache.memory_cache:
                del self.cache.memory_cache[key]
                self.logger.debug(
                    "Invalidated from L1 cache",
                    key=key
                )
            
            # L2: Redis cache
            if not skip_redis:
                deleted = await self.redis_cache.delete(key)
                if deleted:
                    self.logger.debug(
                        "Invalidated from L2 cache",
                        key=key
                    )
            
            # L3: Firestore
            if hasattr(self.cache, 'firestore_cache') and self.cache.firestore_cache:
                try:
                    self.cache.firestore_cache.collection("cache").document(key).delete()
                    self.logger.debug(
                        "Invalidated from L3 cache",
                        key=key
                    )
                except Exception as e:
                    self.logger.warning(
                        "Failed to delete from Firestore",
                        key=key,
                        error=str(e)
                    )
                    
        except Exception as e:
            self.logger.warning(
                "Failed to invalidate from all tiers",
                key=key,
                error=str(e)
            )
    
    async def smart_ttl(self, key: str, base_ttl: int) -> int:
        """
        Calculate smart TTL based on access patterns.
        
        @param key: Cache key to calculate TTL for
        @type key: str
        @param base_ttl: Base TTL in seconds
        @type base_ttl: int
        @return: Adjusted TTL in seconds
        @rtype: int
        """
        try:
            # Get access statistics from distributed store
            stats = await self._get_access_stats_from_redis(key)
            
            if not stats:
                return base_ttl
            
            # Adjust TTL based on access frequency
            access_rate = stats["access_count"] / max(stats["age_hours"], 1)
            
            if access_rate > 10:  # Very hot
                adjusted_ttl = base_ttl * 2
            elif access_rate > 5:  # Hot
                adjusted_ttl = int(base_ttl * 1.5)
            elif access_rate < 1:  # Cold
                adjusted_ttl = base_ttl // 2
            else:
                adjusted_ttl = base_ttl
            
            self.logger.debug(
                "Calculated smart TTL",
                key=key,
                base_ttl=base_ttl,
                adjusted_ttl=adjusted_ttl,
                access_rate=access_rate
            )
            
            return adjusted_ttl
            
        except Exception as e:
            self.logger.warning(
                "Failed to calculate smart TTL",
                key=key,
                error=str(e)
            )
            return base_ttl
    
    async def _get_access_stats_from_redis(self, key: str) -> Optional[Dict]:
        """
        Get access statistics from Redis (distributed-safe).
        
        @param key: Cache key to get stats for
        @type key: str
        @return: Access statistics if available
        @rtype: Optional[Dict]
        """
        try:
            stats_key = f"{self.stats_prefix}{key}"
            stats = await self.redis_cache.hgetall(stats_key)
            
            if stats:
                return {
                    "access_count": int(stats.get("access_count", 0)),
                    "age_hours": float(stats.get("age_hours", 1))
                }
        except Exception as e:
            self.logger.debug(
                "Failed to get access stats",
                key=key,
                error=str(e)
            )
        
        return None
    
    async def update_access_stats(self, key: str):
        """
        Update access statistics for a cache key.
        
        @param key: Cache key to update stats for
        @type key: str
        """
        try:
            stats_key = f"{self.stats_prefix}{key}"
            
            # Use pipeline for atomic operations
            pipeline = self.redis_cache.pipeline()
            pipeline.hincrby(stats_key, "access_count", 1)
            pipeline.hset(stats_key, "last_access", datetime.now().isoformat())
            pipeline.expire(stats_key, 86400)  # 24 hour TTL for stats
            await pipeline.execute()
            
        except Exception as e:
            self.logger.debug(
                "Failed to update access stats",
                key=key,
                error=str(e)
            )
    
    async def clear_expired_dependencies(self):
        """
        Clean up expired dependency tracking entries using SCAN.
        """
        try:
            cleaned_count = 0
            
            # Use SCAN to find all dependency keys
            cursor = 0
            pattern = f"{self.dependency_prefix}*"
            
            while True:
                cursor, keys = await self.redis_cache.scan(
                    cursor,
                    match=pattern,
                    count=100
                )
                
                for key in keys:
                    # Check if the key still exists
                    ttl = await self.redis_cache.ttl(key)
                    if ttl == -2:  # Key doesn't exist
                        await self.redis_cache.delete(key)
                        cleaned_count += 1
                
                if cursor == 0:
                    break
            
            if cleaned_count > 0:
                self.logger.info(
                    "Cleaned expired dependencies",
                    count=cleaned_count
                )
                
        except Exception as e:
            self.logger.warning(
                "Failed to clean expired dependencies",
                error=str(e)
            )
    
    async def get_cache_info(self, pattern: str = "*") -> Dict:
        """
        Get information about cached keys matching a pattern using SCAN.
        
        @param pattern: Pattern to match
        @type pattern: str
        @return: Cache information
        @rtype: Dict
        """
        try:
            info = {
                "total_keys": 0,
                "namespaces": {},
                "total_memory": 0
            }
            
            cursor = 0
            
            while True:
                cursor, keys = await self.redis_cache.scan(
                    cursor,
                    match=pattern,
                    count=100
                )
                
                for key in keys:
                    info["total_keys"] += 1
                    
                    # Extract namespace
                    parts = key.split(":")
                    if len(parts) >= 2:
                        namespace = parts[1]
                        info["namespaces"][namespace] = info["namespaces"].get(namespace, 0) + 1
                    
                    # Get memory usage
                    try:
                        memory = await self.redis_cache.memory_usage(key)
                        if memory:
                            info["total_memory"] += memory
                    except Exception:
                        pass  # Memory usage not available in all Redis versions
                
                if cursor == 0:
                    break
            
            return info
            
        except Exception as e:
            self.logger.error(
                "Failed to get cache info",
                pattern=pattern,
                error=str(e)
            )
            return {"error": str(e)}
    
    async def close(self):
        """Close Redis connections gracefully."""
        try:
            await self.redis_cache.close()
            self.logger.info("Cache invalidator connections closed")
        except Exception as e:
            self.logger.warning(
                "Error closing invalidator connections",
                error=str(e)
            )
