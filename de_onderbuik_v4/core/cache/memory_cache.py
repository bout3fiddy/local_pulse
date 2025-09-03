"""
Simple In-Memory Cache for Development/Testing

Purpose:
    Provide a basic caching layer for the critical path that proves
    the caching contract works before implementing Redis/Firestore layers.

Critical Components:
    - MemoryCache: Simple dict-based cache with TTL
    - CacheEntry: Data structure for cached values
    - Statistics tracking for monitoring

Navigation Guide:
    1. get(): Retrieve cached value with expiration check
    2. set(): Store value with TTL
    3. get_stats(): Monitor cache performance
    4. health_check(): Basic health status

Design Decisions:
    - Use simple dict instead of LRU for clarity
    - Track statistics for performance monitoring
    - Automatic expiration on get() rather than background cleanup
    - NOT suitable for production (no size limits, single-node only)

Dependencies:
    - Used by: Critical path API
    - Depends on: None

Example Usage:
    cache = MemoryCache(default_ttl=1800)
    await cache.set("key", {"data": "value"}, ttl=3600)
    result = await cache.get("key")  # Returns {"data": "value"} or None
"""

import time
import logging
from typing import Any, Optional, Dict
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """
    Cache entry with expiration.

    Attributes:
        value: The cached value
        expires_at: Unix timestamp when entry expires
    """
    value: Any
    expires_at: float

    def is_expired(self) -> bool:
        """Check if entry has expired."""
        return time.time() > self.expires_at


class MemoryCache:
    """
    Simple in-memory cache for development/testing.
    NOT suitable for production - will be replaced with Redis.

    Limitations:
    - No size limits (can cause OOM)
    - Single-node only (no distribution)
    - Lost on restart
    - No background cleanup

    This implementation proves the caching contract works
    before adding complexity.
    """

    def __init__(self, default_ttl: int = 1800):
        """
        Initialize memory cache.

        Args:
            default_ttl: Default time-to-live in seconds (30 minutes)
        """
        self.default_ttl = default_ttl
        self.cache: Dict[str, CacheEntry] = {}
        self.stats = {
            'hits': 0,
            'misses': 0,
            'sets': 0,
            'expirations': 0
        }

        logger.info(f"Initialized MemoryCache with {default_ttl}s default TTL")

    async def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.

        Returns None if key doesn't exist or has expired.
        Automatically removes expired entries on access.
        """

        if key in self.cache:
            entry = self.cache[key]

            if entry.is_expired():
                # Remove expired entry
                del self.cache[key]
                self.stats['misses'] += 1
                self.stats['expirations'] += 1

                logger.debug(f"Cache miss (expired): {key}")
                return None

            self.stats['hits'] += 1
            logger.debug(f"Cache hit: {key}")
            return entry.value

        self.stats['misses'] += 1
        logger.debug(f"Cache miss: {key}")
        return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Set value in cache with TTL.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds (uses default if None)
        """

        ttl = ttl or self.default_ttl
        expires_at = time.time() + ttl

        self.cache[key] = CacheEntry(value=value, expires_at=expires_at)
        self.stats['sets'] += 1

        logger.debug(f"Cache set: {key} (TTL: {ttl}s)")

    async def health_check(self) -> Dict[str, str]:
        """
        Check cache health.

        Memory cache is always "healthy" unless OOM.
        """
        return {"memory_cache": "healthy"}

    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics for monitoring.

        Returns:
            Dictionary with hit rate, cache size, and operation counts
        """

        total_requests = self.stats['hits'] + self.stats['misses']
        hit_rate = self.stats['hits'] / total_requests if total_requests > 0 else 0.0

        return {
            **self.stats,
            'hit_rate': hit_rate,
            'cache_size': len(self.cache),
            'total_requests': total_requests
        }

    def clear(self) -> None:
        """
        Clear all cache entries.

        Useful for testing and cache invalidation scenarios.
        """

        size = len(self.cache)
        self.cache.clear()

        logger.info(f"Cache cleared ({size} entries removed)")
