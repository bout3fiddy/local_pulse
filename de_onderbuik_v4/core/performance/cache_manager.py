"""
Cache Manager - High-Level Cache Orchestration

Purpose:
    Orchestrates multiple cache layers and strategies for optimal
    performance with automatic fallbacks and intelligent routing.

Critical Components:
    - CacheManager: Main orchestration interface
    - CacheStrategy: Strategy pattern for different cache types
    - CacheRouter: Intelligent cache selection

Navigation Guide:
    1. Cache strategy definitions (lines 40-80)
    2. Cache routing logic (lines 81-120)
    3. Multi-level operations (lines 121-180)
    4. Statistics and monitoring (lines 181-220)

Design Decisions:
    - Strategy pattern for cache types
    - Automatic fallback on cache failures
    - Intelligent routing based on data type
    - Trade-off: Complexity vs performance optimization

Dependencies:
    - Used by: API endpoints, search engines
    - Depends on: CacheCollection, memory cache
    - External: None

Example Usage:
    cache_mgr = CacheManager(db_manager)
    await cache_mgr.initialize()

    # Cache with automatic routing
    await cache_mgr.set("user:123", user_data, strategy="user")
    
    # Get with fallback
    result = await cache_mgr.get("query:jazz", fallback_fn=search_fn)

Performance Notes:
    - Memory cache: <1ms
    - ChromaDB cache: <10ms
    - Strategy routing: <0.1ms
    - Fallback execution: Variable
"""

from typing import Optional, Any, Dict, Callable, Awaitable
from datetime import datetime
from enum import Enum
from dataclasses import dataclass

from ..collections.cache_collection import CacheCollection
from ..cache.memory_cache import MemoryCache
from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# CACHE STRATEGIES
# ============================================================================

class CacheStrategy(str, Enum):
    """Cache strategy types."""
    MEMORY_ONLY = "memory_only"      # L1 only - fastest
    PERSISTENT_ONLY = "persistent_only"  # ChromaDB only
    MULTI_LEVEL = "multi_level"      # L1 + ChromaDB
    USER_DATA = "user_data"          # Long TTL, persistent
    QUERY_RESULTS = "query_results"  # Medium TTL, multi-level
    TEMPORARY = "temporary"          # Short TTL, memory only

@dataclass
class CacheConfig:
    """Configuration for cache strategy."""
    strategy: CacheStrategy
    ttl_seconds: int
    use_memory: bool = True
    use_persistent: bool = True
    memory_ttl: int = 300  # 5 minutes
    persistent_ttl: int = 3600  # 1 hour

# ============================================================================
# CACHE MANAGER
# ============================================================================

class CacheManager:
    """
    High-level cache orchestration with multiple strategies.

    Provides intelligent cache routing, automatic fallbacks,
    and performance optimization across cache layers.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize cache manager."""
        self.db_manager = db_manager
        self.memory_cache = MemoryCache(max_size_mb=50)
        self.persistent_cache = None
        
        # Strategy configurations
        self.strategies = {
            CacheStrategy.MEMORY_ONLY: CacheConfig(
                strategy=CacheStrategy.MEMORY_ONLY,
                ttl_seconds=300,
                use_memory=True,
                use_persistent=False
            ),
            CacheStrategy.PERSISTENT_ONLY: CacheConfig(
                strategy=CacheStrategy.PERSISTENT_ONLY,
                ttl_seconds=3600,
                use_memory=False,
                use_persistent=True
            ),
            CacheStrategy.MULTI_LEVEL: CacheConfig(
                strategy=CacheStrategy.MULTI_LEVEL,
                ttl_seconds=3600,
                use_memory=True,
                use_persistent=True,
                memory_ttl=300,
                persistent_ttl=3600
            ),
            CacheStrategy.USER_DATA: CacheConfig(
                strategy=CacheStrategy.USER_DATA,
                ttl_seconds=86400,  # 24 hours
                use_memory=True,
                use_persistent=True,
                memory_ttl=1800,    # 30 minutes
                persistent_ttl=86400
            ),
            CacheStrategy.QUERY_RESULTS: CacheConfig(
                strategy=CacheStrategy.QUERY_RESULTS,
                ttl_seconds=1800,   # 30 minutes
                use_memory=True,
                use_persistent=True,
                memory_ttl=300,     # 5 minutes
                persistent_ttl=1800
            ),
            CacheStrategy.TEMPORARY: CacheConfig(
                strategy=CacheStrategy.TEMPORARY,
                ttl_seconds=60,     # 1 minute
                use_memory=True,
                use_persistent=False
            )
        }

    async def initialize(self):
        """Initialize all cache layers."""
        self.persistent_cache = CacheCollection(self.db_manager)
        await self.persistent_cache.initialize()
        
        logger.info("Cache manager initialized with all strategies")

    async def get(self, 
                  key: str, 
                  strategy: CacheStrategy = CacheStrategy.MULTI_LEVEL,
                  fallback_fn: Optional[Callable[[], Awaitable[Any]]] = None) -> Optional[Any]:
        """
        Get value from cache with strategy and fallback.

        @param key: Cache key
        @param strategy: Caching strategy
        @param fallback_fn: Function to call if cache miss
        @return: Cached value or fallback result
        """
        config = self.strategies[strategy]
        start_time = datetime.now()

        try:
            # Try memory cache first if enabled
            if config.use_memory:
                value = self.memory_cache.get(key)
                if value is not None:
                    elapsed_ms = (datetime.now() - start_time).total_seconds() * 1000
                    logger.debug(
                        f"Cache hit (memory): {key}",
                        extra={"key": key, "elapsed_ms": elapsed_ms, "strategy": strategy.value}
                    )
                    return value

            # Try persistent cache if enabled
            if config.use_persistent and self.persistent_cache:
                value = await self.persistent_cache.get(key)
                if value is not None:
                    # Store in memory for next time
                    if config.use_memory:
                        self.memory_cache.set(key, value, ttl=config.memory_ttl)
                    
                    elapsed_ms = (datetime.now() - start_time).total_seconds() * 1000
                    logger.debug(
                        f"Cache hit (persistent): {key}",
                        extra={"key": key, "elapsed_ms": elapsed_ms, "strategy": strategy.value}
                    )
                    return value

            # Cache miss - try fallback
            if fallback_fn:
                logger.debug(f"Cache miss, executing fallback: {key}")
                value = await fallback_fn()
                
                if value is not None:
                    # Cache the result
                    await self.set(key, value, strategy=strategy)
                
                return value

            # Complete miss
            elapsed_ms = (datetime.now() - start_time).total_seconds() * 1000
            logger.debug(
                f"Cache miss: {key}",
                extra={"key": key, "elapsed_ms": elapsed_ms, "strategy": strategy.value}
            )
            return None

        except Exception as e:
            logger.error(f"Cache get error for {key}: {e}")
            
            # Try fallback on error
            if fallback_fn:
                try:
                    return await fallback_fn()
                except Exception as fallback_error:
                    logger.error(f"Fallback failed for {key}: {fallback_error}")
            
            return None

    async def set(self, 
                  key: str, 
                  value: Any, 
                  strategy: CacheStrategy = CacheStrategy.MULTI_LEVEL,
                  ttl_override: Optional[int] = None) -> bool:
        """
        Set value in cache using strategy.

        @param key: Cache key
        @param value: Value to cache
        @param strategy: Caching strategy
        @param ttl_override: Override default TTL
        @return: Success status
        """
        config = self.strategies[strategy]
        ttl = ttl_override or config.ttl_seconds
        
        success = True

        try:
            # Set in memory cache if enabled
            if config.use_memory:
                memory_ttl = ttl_override or config.memory_ttl
                self.memory_cache.set(key, value, ttl=memory_ttl)
                logger.debug(f"Cached in memory: {key} (TTL: {memory_ttl}s)")

            # Set in persistent cache if enabled
            if config.use_persistent and self.persistent_cache:
                persistent_ttl = ttl_override or config.persistent_ttl
                persistent_success = await self.persistent_cache.set(
                    key, value, ttl_seconds=persistent_ttl
                )
                success = success and persistent_success
                logger.debug(f"Cached persistently: {key} (TTL: {persistent_ttl}s)")

            logger.debug(
                f"Cache set: {key}",
                extra={"key": key, "strategy": strategy.value, "ttl": ttl}
            )

            return success

        except Exception as e:
            logger.error(f"Cache set error for {key}: {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete from all cache layers."""
        success = True

        try:
            # Delete from memory
            self.memory_cache.delete(key)
            
            # Delete from persistent
            if self.persistent_cache:
                persistent_success = await self.persistent_cache.delete(key)
                success = success and persistent_success

            logger.debug(f"Cache delete: {key}")
            return success

        except Exception as e:
            logger.error(f"Cache delete error for {key}: {e}")
            return False

    async def clear_all(self) -> bool:
        """Clear all cache layers."""
        success = True

        try:
            # Clear memory
            self.memory_cache.clear()
            
            # Clear persistent
            if self.persistent_cache:
                persistent_success = await self.persistent_cache.clear()
                success = success and persistent_success

            logger.info("All caches cleared")
            return success

        except Exception as e:
            logger.error(f"Cache clear error: {e}")
            return False

    def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive cache statistics."""
        stats = {
            "memory": self.memory_cache.get_stats(),
            "persistent": {},
            "strategies": {
                strategy.value: {
                    "ttl_seconds": config.ttl_seconds,
                    "use_memory": config.use_memory,
                    "use_persistent": config.use_persistent
                }
                for strategy, config in self.strategies.items()
            }
        }

        if self.persistent_cache:
            stats["persistent"] = self.persistent_cache.get_stats()

        return stats

    async def warm_cache(self, keys_and_loaders: Dict[str, Callable]) -> int:
        """
        Warm cache with pre-loaded data.

        @param keys_and_loaders: Dict of key -> loader function
        @return: Number of keys successfully warmed
        """
        warmed = 0
        
        for key, loader_fn in keys_and_loaders.items():
            try:
                value = await loader_fn()
                if value is not None:
                    await self.set(key, value, strategy=CacheStrategy.MULTI_LEVEL)
                    warmed += 1
                    logger.debug(f"Warmed cache: {key}")
            except Exception as e:
                logger.error(f"Failed to warm cache for {key}: {e}")

        logger.info(f"Cache warming completed: {warmed}/{len(keys_and_loaders)} keys")
        return warmed
