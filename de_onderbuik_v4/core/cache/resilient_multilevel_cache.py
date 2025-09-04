# core/cache/resilient_multilevel_cache.py

"""
Resilient Multi-Level Cache Implementation

Purpose:
    Implement the three-tier caching strategy from ARCHITECTURE.md with
    resilience at each level. Provides L1 (memory), L2 (Redis), and
    L3 (Firestore) caching with automatic promotion and fallback.

Critical Components:
    - MultiLevelCache: Main cache orchestrator
    - L1MemoryCache: In-process LRU cache
    - L2RedisCache: Distributed Redis cache with circuit breaker
    - L3FirestoreCache: Persistent Firestore cache with circuit breaker

Navigation Guide:
    1. Start with get() method for cache retrieval flow
    2. Review set() method for write-through strategy
    3. Check _promote_between_levels() for cache promotion
    4. Examine health checks for monitoring

Design Decisions:
    - Write-through to all levels for consistency
    - Automatic promotion on cache hits
    - Circuit breakers on L2/L3 for resilience
    - Configurable TTLs per level
    - Graceful degradation when levels fail

Dependencies:
    - Redis for L2 (optional, can degrade to L1+L3)
    - Firestore for L3 (optional, can degrade to L1+L2)

Example Usage:
    ```python
    cache = MultiLevelCache(project_id="my-project")
    
    # Get with automatic level selection
    result = await cache.get("query_key")
    
    # Set with write-through to all levels
    await cache.set("query_key", response_data, ttl_seconds=3600)
    ```
"""

import asyncio
import json
import time
from typing import Optional, Any, Dict
from collections import OrderedDict
import hashlib
import logging

from core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig

logger = logging.getLogger(__name__)

class L1MemoryCache:
    """
    Level 1: In-memory LRU cache.
    Fastest access, limited size, per-instance.
    """
    
    def __init__(self, max_size: int = 100):
        self.cache = OrderedDict()
        self.max_size = max_size
        self.stats = {
            "hits": 0,
            "misses": 0,
            "sets": 0,
            "evictions": 0
        }
    
    async def get(self, key: str) -> Optional[Dict[str, Any]]:
        """Get from L1 cache."""
        if key in self.cache:
            entry = self.cache[key]
            
            # Check expiration
            if entry["expires_at"] > time.time():
                self.cache.move_to_end(key)  # LRU update
                self.stats["hits"] += 1
                return entry["data"]
            else:
                # Expired, remove it
                del self.cache[key]
        
        self.stats["misses"] += 1
        return None
    
    async def set(self, key: str, value: Dict[str, Any], ttl_seconds: int = 300):
        """Set in L1 cache."""
        self.cache[key] = {
            "data": value,
            "expires_at": time.time() + ttl_seconds
        }
        self.cache.move_to_end(key)
        self.stats["sets"] += 1
        
        # Evict oldest if over limit
        while len(self.cache) > self.max_size:
            self.cache.popitem(last=False)
            self.stats["evictions"] += 1
    
    def get_stats(self) -> Dict[str, Any]:
        """Get L1 cache statistics."""
        hit_rate = 0
        total = self.stats["hits"] + self.stats["misses"]
        if total > 0:
            hit_rate = self.stats["hits"] / total
        
        return {
            "size": len(self.cache),
            "max_size": self.max_size,
            "hit_rate": hit_rate,
            **self.stats
        }

class L2RedisCache:
    """
    Level 2: Redis distributed cache.
    Fast access, larger size, shared across instances.
    """
    
    def __init__(self, redis_url: str = "redis://localhost:6379"):
        self.redis_url = redis_url
        self.redis_client = None  # Would be initialized with actual Redis client
        
        self.circuit = CircuitBreaker(
            "redis_cache",
            CircuitBreakerConfig(
                failure_threshold=3,
                recovery_timeout=30,
                timeout=1.0  # Redis should be fast
            )
        )
        
        self.stats = {
            "hits": 0,
            "misses": 0,
            "sets": 0,
            "failures": 0
        }
    
    async def get(self, key: str, correlation_id: str = "") -> Optional[Dict[str, Any]]:
        """Get from L2 cache with circuit breaker."""
        
        async def _redis_get():
            # Simulated Redis get (replace with actual Redis client)
            await asyncio.sleep(0.005)  # Simulate 5ms Redis latency
            
            # Simulate cache hit/miss
            import random
            if random.random() < 0.3:  # 30% hit rate
                self.stats["hits"] += 1
                return {"cached": "redis_data"}
            else:
                self.stats["misses"] += 1
                return None
        
        async def _redis_fallback():
            self.stats["failures"] += 1
            return None
        
        try:
            return await self.circuit.call(
                _redis_get,
                fallback=_redis_fallback,
                correlation_id=correlation_id
            )
        except Exception as e:
            logger.warning(f"L2 cache get failed: {e}")
            return None
    
    async def set(
        self,
        key: str,
        value: Dict[str, Any],
        ttl_seconds: int = 3600,
        correlation_id: str = ""
    ):
        """Set in L2 cache with circuit breaker."""
        
        async def _redis_set():
            # Simulated Redis set (replace with actual Redis client)
            await asyncio.sleep(0.002)  # Simulate 2ms Redis latency
            self.stats["sets"] += 1
        
        async def _redis_fallback():
            self.stats["failures"] += 1
        
        try:
            await self.circuit.call(
                _redis_set,
                fallback=_redis_fallback,
                correlation_id=correlation_id
            )
        except Exception as e:
            logger.warning(f"L2 cache set failed: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get L2 cache statistics."""
        hit_rate = 0
        total = self.stats["hits"] + self.stats["misses"]
        if total > 0:
            hit_rate = self.stats["hits"] / total
        
        return {
            "hit_rate": hit_rate,
            "circuit_state": self.circuit.state.value,
            **self.stats
        }

class L3FirestoreCache:
    """
    Level 3: Firestore persistent cache.
    Slower access, unlimited size, persistent.
    """
    
    def __init__(self, project_id: str):
        self.project_id = project_id
        
        self.circuit = CircuitBreaker(
            "firestore_cache",
            CircuitBreakerConfig(
                failure_threshold=3,
                recovery_timeout=60,
                timeout=5.0  # Firestore can be slower
            )
        )
        
        self.stats = {
            "hits": 0,
            "misses": 0,
            "sets": 0,
            "failures": 0
        }
    
    async def get(self, key: str, correlation_id: str = "") -> Optional[Dict[str, Any]]:
        """Get from L3 cache with circuit breaker."""
        
        async def _firestore_get():
            # Simulated Firestore get (replace with actual Firestore client)
            await asyncio.sleep(0.03)  # Simulate 30ms Firestore latency
            
            # Simulate cache hit/miss
            import random
            if random.random() < 0.5:  # 50% hit rate
                self.stats["hits"] += 1
                return {"cached": "firestore_data"}
            else:
                self.stats["misses"] += 1
                return None
        
        async def _firestore_fallback():
            self.stats["failures"] += 1
            return None
        
        try:
            return await self.circuit.call(
                _firestore_get,
                fallback=_firestore_fallback,
                correlation_id=correlation_id
            )
        except Exception as e:
            logger.warning(f"L3 cache get failed: {e}")
            return None
    
    async def set(
        self,
        key: str,
        value: Dict[str, Any],
        ttl_seconds: int = 86400,
        correlation_id: str = ""
    ):
        """Set in L3 cache with circuit breaker."""
        
        async def _firestore_set():
            # Simulated Firestore set (replace with actual Firestore client)
            await asyncio.sleep(0.05)  # Simulate 50ms Firestore latency
            self.stats["sets"] += 1
        
        async def _firestore_fallback():
            self.stats["failures"] += 1
        
        try:
            await self.circuit.call(
                _firestore_set,
                fallback=_firestore_fallback,
                correlation_id=correlation_id
            )
        except Exception as e:
            logger.warning(f"L3 cache set failed: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get L3 cache statistics."""
        hit_rate = 0
        total = self.stats["hits"] + self.stats["misses"]
        if total > 0:
            hit_rate = self.stats["hits"] / total
        
        return {
            "hit_rate": hit_rate,
            "circuit_state": self.circuit.state.value,
            **self.stats
        }

class MultiLevelCache:
    """
    Multi-level cache orchestrator.
    
    Implements the caching strategy from ARCHITECTURE.md:
    - L1: Memory (instant, <1ms)
    - L2: Redis (fast, 1-5ms)
    - L3: Firestore (persistent, 10-50ms)
    
    Features automatic promotion and graceful degradation.
    """
    
    def __init__(
        self,
        project_id: str,
        redis_url: Optional[str] = None,
        l1_size: int = 100
    ):
        self.l1 = L1MemoryCache(max_size=l1_size)
        self.l2 = L2RedisCache(redis_url) if redis_url else None
        self.l3 = L3FirestoreCache(project_id)
        
        self.stats = {
            "total_gets": 0,
            "total_sets": 0,
            "l1_hits": 0,
            "l2_hits": 0,
            "l3_hits": 0,
            "misses": 0
        }
    
    async def get(self, key: str, correlation_id: str = "") -> Optional[Dict[str, Any]]:
        """
        Get from cache with automatic level selection.
        
        Tries L1 → L2 → L3 in order.
        Promotes hits to higher levels.
        """
        
        self.stats["total_gets"] += 1
        
        # Try L1
        result = await self.l1.get(key)
        if result:
            self.stats["l1_hits"] += 1
            logger.debug(
                f"L1 cache hit for {key}",
                extra={"correlation_id": correlation_id}
            )
            return result
        
        # Try L2 if available
        if self.l2:
            result = await self.l2.get(key, correlation_id)
            if result:
                self.stats["l2_hits"] += 1
                logger.debug(
                    f"L2 cache hit for {key}",
                    extra={"correlation_id": correlation_id}
                )
                # Promote to L1
                await self.l1.set(key, result, ttl_seconds=300)
                return result
        
        # Try L3
        result = await self.l3.get(key, correlation_id)
        if result:
            self.stats["l3_hits"] += 1
            logger.debug(
                f"L3 cache hit for {key}",
                extra={"correlation_id": correlation_id}
            )
            # Promote to L2 and L1
            if self.l2:
                await self.l2.set(key, result, ttl_seconds=3600, correlation_id=correlation_id)
            await self.l1.set(key, result, ttl_seconds=300)
            return result
        
        # Cache miss
        self.stats["misses"] += 1
        logger.debug(
            f"Cache miss for {key}",
            extra={"correlation_id": correlation_id}
        )
        return None
    
    async def set(
        self,
        key: str,
        value: Dict[str, Any],
        ttl_seconds: Optional[int] = None,
        correlation_id: str = ""
    ):
        """
        Set in cache with write-through to all levels.
        
        Uses different TTLs per level:
        - L1: 5 minutes
        - L2: 1 hour
        - L3: 24 hours
        """
        
        self.stats["total_sets"] += 1
        
        # Write to all levels in parallel for speed
        tasks = []
        
        # L1: 5 minutes
        tasks.append(self.l1.set(key, value, ttl_seconds or 300))
        
        # L2: 1 hour
        if self.l2:
            tasks.append(
                self.l2.set(key, value, ttl_seconds or 3600, correlation_id)
            )
        
        # L3: 24 hours
        tasks.append(
            self.l3.set(key, value, ttl_seconds or 86400, correlation_id)
        )
        
        # Execute all writes in parallel
        await asyncio.gather(*tasks, return_exceptions=True)
        
        logger.debug(
            f"Cached {key} across all levels",
            extra={"correlation_id": correlation_id}
        )
    
    async def health_check(self) -> Dict[str, str]:
        """Check health of all cache levels."""
        health = {
            "l1": "healthy"  # L1 is always healthy (in-memory)
        }
        
        # Check L2
        if self.l2:
            if self.l2.circuit.state.value == "open":
                health["l2"] = "degraded"
            else:
                health["l2"] = "healthy"
        else:
            health["l2"] = "disabled"
        
        # Check L3
        if self.l3.circuit.state.value == "open":
            health["l3"] = "degraded"
        else:
            health["l3"] = "healthy"
        
        return health
    
    def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive cache statistics."""
        hit_rate = 0
        if self.stats["total_gets"] > 0:
            total_hits = (
                self.stats["l1_hits"] +
                self.stats["l2_hits"] +
                self.stats["l3_hits"]
            )
            hit_rate = total_hits / self.stats["total_gets"]
        
        return {
            "overall_hit_rate": hit_rate,
            "stats": self.stats,
            "l1": self.l1.get_stats(),
            "l2": self.l2.get_stats() if self.l2 else {"status": "disabled"},
            "l3": self.l3.get_stats()
        }
