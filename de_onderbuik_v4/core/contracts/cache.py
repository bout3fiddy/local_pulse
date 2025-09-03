# core/contracts/cache.py

"""
Multi-level cache contracts - speed without sacrificing consistency.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional, Dict, List
from dataclasses import dataclass
from enum import Enum
from datetime import timedelta

class CacheLevel(Enum):
    """Cache hierarchy levels."""
    L1_MEMORY = "memory"      # <1ms, process-local
    L2_REDIS = "redis"        # 1-5ms, distributed
    L3_FIRESTORE = "firestore"  # 10-50ms, persistent

@dataclass
class CacheEntry:
    """Cache entry with metadata."""
    key: str
    value: Any
    level: CacheLevel
    ttl_seconds: int
    created_at: float
    access_count: int = 0
    last_accessed: float = 0
    cost_usd: float = 0.0  # Cost saved by cache hit

    @property
    def is_hot(self) -> bool:
        """Hot data should be promoted to faster cache."""
        return self.access_count > 10

class CacheStrategy(ABC):
    """Abstract cache strategy contract."""

    @abstractmethod
    async def get(
        self,
        key: str,
        correlation_id: str = ""
    ) -> Optional[CacheEntry]:
        """
        Get from cache with automatic promotion.

        MUST check all levels in order (L1 → L2 → L3).
        MUST promote hot entries to faster levels.
        MUST track access patterns for optimization.
        """
        pass

    @abstractmethod
    async def set(
        self,
        key: str,
        value: Any,
        ttl: timedelta,
        correlation_id: str = ""
    ) -> None:
        """
        Set in appropriate cache level.

        MUST determine optimal level based on data size.
        MUST handle serialization transparently.
        MUST NOT block on write (fire-and-forget).
        """
        pass

    @abstractmethod
    async def invalidate(
        self,
        pattern: str,
        correlation_id: str = ""
    ) -> int:
        """
        Invalidate entries matching pattern.

        Returns: Number of entries invalidated.
        """
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics for monitoring.

        Returns: Hit rates, memory usage, cost savings.
        """
        pass
