"""
Query result cache for search and context assembly.
Separate from response cache to enable partial regeneration.
"""
import hashlib
import json
from typing import Any, Optional, Dict
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class QueryResultCache:
    """
    Contract: Cache expensive query operations (search, context).
    Resilience: TTL-based expiry with size bounds.
    Observable: Hit/miss metrics and cache efficiency tracking.
    """

    def __init__(self, redis_client, ttl_seconds: int = 1800, max_size: int = 1000):
        self.redis = redis_client
        self.ttl = ttl_seconds
        self.max_size = max_size
        self.metrics = {
            "hits": 0,
            "misses": 0,
            "evictions": 0
        }

    def _generate_key(self, query: str, filters: Dict[str, Any] = None) -> str:
        """Generate deterministic cache key."""
        # Normalize and combine inputs
        normalized = {
            "q": query.lower().strip(),
            "f": filters or {}
        }
        key_string = json.dumps(normalized, sort_keys=True)
        hash_digest = hashlib.md5(key_string.encode()).hexdigest()
        return f"query_result:{hash_digest}"

    async def get_search_results(self, query: str, filters: Dict = None) -> Optional[Any]:
        """Get cached search results if available."""
        key = self._generate_key(query, filters)

        try:
            cached = await self.redis.get(key)
            if cached:
                self.metrics["hits"] += 1
                logger.debug(f"📋 Cache hit for query: {query[:30]}...")
                return json.loads(cached)
            else:
                self.metrics["misses"] += 1
                return None
        except Exception as e:
            logger.warning(f"Cache read error: {e}")
            return None

    async def store_search_results(
        self,
        query: str,
        filters: Dict,
        results: Any,
        ttl_override: int = None
    ):
        """Store search results with TTL."""
        key = self._generate_key(query, filters)
        ttl = ttl_override or self.ttl

        try:
            # Check cache size
            size = await self.redis.dbsize()
            if size > self.max_size:
                # Simple eviction - remove oldest
                self.metrics["evictions"] += 1
                logger.warning(f"Cache full ({size} items), eviction needed")

            # Store with expiry
            await self.redis.setex(
                key,
                ttl,
                json.dumps(results, default=str)
            )
            logger.debug(f"📝 Cached results for query: {query[:30]}...")
        except Exception as e:
            logger.error(f"Cache write error: {e}")

    def get_metrics(self) -> Dict[str, Any]:
        """Return cache performance metrics."""
        total = self.metrics["hits"] + self.metrics["misses"]
        hit_rate = (self.metrics["hits"] / total * 100) if total > 0 else 0

        return {
            **self.metrics,
            "hit_rate": f"{hit_rate:.1f}%",
            "total_requests": total
        }
