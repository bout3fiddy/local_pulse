# core/cache/multilevel_cache.py

"""
Multi-level cache implementation as specified in ARCHITECTURE.md.
L1: In-memory (instant), L2: Redis (1-5ms), L3: Firestore (10-50ms)

Purpose: Implement multi-level caching with automatic promotion/demotion
Critical Components: Three cache levels with fallback chain
Navigation: L1 -> L2 -> L3 with automatic data promotion
Design Decisions: Memory cache limited to 100 entries, LRU eviction
Dependencies: Redis, Firestore, asyncio
Example Usage:
    cache = MultiLevelCache(redis_ops, firestore_client)
    value = await cache.get("key")  # Checks L1->L2->L3
"""

import time
from collections import OrderedDict
from typing import Any, Optional, Dict
from dataclasses import dataclass
import logging
import asyncio

from core.state.redis_operations import RedisOperations

logger = logging.getLogger(__name__)

@dataclass
class CacheEntry:
    """Cache entry with metadata."""
    value: Any
    timestamp: float
    access_count: int = 0
    
    def touch(self):
        """Update access metadata."""
        self.access_count += 1
        self.timestamp = time.time()

class SimpleMultiLevelCache:
    """
    Simple three-level cache implementation without circuit breakers.
    Use this for basic caching needs. For production with resilience,
    use MultiLevelCache from resilient_multilevel_cache.py instead.
    
    L1: In-memory cache (100 entries, LRU)
    L2: Redis cache (distributed, 1-5ms)
    L3: Firestore cache (persistent, 10-50ms)
    
    Features automatic promotion of hot data to faster levels.
    """
    
    def __init__(
        self,
        redis_ops: RedisOperations,
        firestore_client: Any = None,
        l1_max_size: int = 100,
        l2_ttl: int = 3600,
        l3_ttl: int = 86400,
        promotion_threshold: int = 3
    ):
        # L1: Memory cache with LRU eviction
        self.l1_cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self.l1_max_size = l1_max_size
        
        # L2: Redis cache
        self.redis_ops = redis_ops
        self.l2_ttl = l2_ttl
        
        # L3: Firestore cache (optional)
        self.firestore = firestore_client
        self.l3_ttl = l3_ttl
        
        # Promotion settings
        self.promotion_threshold = promotion_threshold
        
        # Statistics
        self.stats = {
            'l1_hits': 0,
            'l1_misses': 0,
            'l2_hits': 0,
            'l2_misses': 0,
            'l3_hits': 0,
            'l3_misses': 0,
            'promotions': 0
        }
    
    async def get(self, key: str, correlation_id: str = "") -> Optional[Any]:
        """
        Get value from cache hierarchy.
        Checks L1 -> L2 -> L3, promoting hot data upward.
        """
        
        # L1: Memory cache (instant)
        if key in self.l1_cache:
            entry = self.l1_cache[key]
            entry.touch()
            
            # Move to end (LRU)
            self.l1_cache.move_to_end(key)
            
            self.stats['l1_hits'] += 1
            logger.debug(f"L1 cache hit: {key}", extra={"correlation_id": correlation_id})
            return entry.value
        
        self.stats['l1_misses'] += 1
        
        # L2: Redis cache (1-5ms)
        value = await self.redis_ops.get(f"cache:{key}", correlation_id)
        if value is not None:
            self.stats['l2_hits'] += 1
            logger.debug(f"L2 cache hit: {key}", extra={"correlation_id": correlation_id})
            
            # Promote to L1
            await self._promote_to_l1(key, value)
            
            return value
        
        self.stats['l2_misses'] += 1
        
        # L3: Firestore cache (10-50ms)
        if self.firestore:
            value = await self._get_from_firestore(key, correlation_id)
            if value is not None:
                self.stats['l3_hits'] += 1
                logger.debug(f"L3 cache hit: {key}", extra={"correlation_id": correlation_id})
                
                # Promote to L2 and potentially L1
                await self._promote_to_l2(key, value, correlation_id)
                
                return value
        
        self.stats['l3_misses'] += 1
        return None
    
    async def set(
        self,
        key: str,
        value: Any,
        correlation_id: str = ""
    ) -> bool:
        """
        Set value in all cache levels.
        Writes to L3 first (persistent), then L2, then L1.
        """
        
        try:
            # Write to L3 (Firestore) first for persistence
            if self.firestore:
                await self._set_in_firestore(key, value, correlation_id)
            
            # Write to L2 (Redis)
            await self.redis_ops.set(
                f"cache:{key}",
                value,
                self.l2_ttl,
                correlation_id
            )
            
            # Write to L1 (Memory)
            await self._promote_to_l1(key, value)
            
            logger.debug(
                f"Multi-level cache SET: {key}",
                extra={"correlation_id": correlation_id}
            )
            return True
            
        except Exception as e:
            logger.error(
                f"Multi-level cache SET error: {e}",
                extra={"correlation_id": correlation_id}
            )
            return False
    
    async def _promote_to_l1(self, key: str, value: Any):
        """Promote value to L1 memory cache with LRU eviction."""
        
        # Evict oldest if at capacity
        if len(self.l1_cache) >= self.l1_max_size:
            self.l1_cache.popitem(last=False)
        
        self.l1_cache[key] = CacheEntry(
            value=value,
            timestamp=time.time()
        )
        self.stats['promotions'] += 1
    
    async def _promote_to_l2(
        self,
        key: str,
        value: Any,
        correlation_id: str
    ):
        """Promote value from L3 to L2."""
        
        await self.redis_ops.set(
            f"cache:{key}",
            value,
            self.l2_ttl,
            correlation_id
        )
        self.stats['promotions'] += 1
    
    async def _get_from_firestore(
        self,
        key: str,
        correlation_id: str
    ) -> Optional[Any]:
        """Get value from Firestore (L3 cache)."""
        
        if not self.firestore:
            return None
        
        try:
            doc = self.firestore.collection('cache').document(key).get()
            if doc.exists:
                return doc.to_dict().get('value')
        except Exception as e:
            logger.error(
                f"Firestore GET error: {e}",
                extra={"correlation_id": correlation_id}
            )
        
        return None
    
    async def _set_in_firestore(
        self,
        key: str,
        value: Any,
        correlation_id: str
    ):
        """Set value in Firestore (L3 cache)."""
        
        if not self.firestore:
            return
        
        try:
            self.firestore.collection('cache').document(key).set({
                'value': value,
                'timestamp': time.time(),
                'ttl': self.l3_ttl
            })
        except Exception as e:
            logger.error(
                f"Firestore SET error: {e}",
                extra={"correlation_id": correlation_id}
            )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        
        total_hits = self.stats['l1_hits'] + self.stats['l2_hits'] + self.stats['l3_hits']
        total_misses = self.stats['l1_misses']  # Only count final misses
        
        return {
            **self.stats,
            'l1_size': len(self.l1_cache),
            'l1_hit_rate': self.stats['l1_hits'] / (self.stats['l1_hits'] + self.stats['l1_misses']) if self.stats['l1_misses'] > 0 else 1.0,
            'overall_hit_rate': total_hits / (total_hits + total_misses) if total_misses > 0 else 1.0
        }
