"""
Cache Collection - High-Performance Response Caching

Purpose:
    Provides sub-50ms response caching with automatic TTL
    management for frequently accessed queries and results.

Critical Components:
    - CacheCollection: Main cache storage with TTL
    - CacheEntry: Cached data structure
    - CacheStats: Performance metrics

Navigation Guide:
    1. Cache entry model (lines 40-100)
    2. Get/set operations (lines 101-200)
    3. TTL management (lines 201-250)
    4. Statistics tracking (lines 251-300)

Design Decisions:
    - 5-minute default TTL for responses
    - LRU eviction when size limit reached
    - Separate TTL per entry type
    - Trade-off: Memory usage vs response time

Dependencies:
    - Used by: API endpoints, search engine
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    cache = CacheCollection(db_manager)

    # Cache API response
    await cache.set(
        key="query:jazz_tonight",
        value=search_results,
        ttl_seconds=300
    )

    # Get cached response
    result = await cache.get("query:jazz_tonight")

Performance Notes:
    - Cache hit: <10ms
    - Cache miss: <20ms (lookup only)
    - Set operation: <30ms
    - Cleanup sweep: <100ms per 1000 entries
"""

from typing import Optional, Any, Dict, List
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import json
import hashlib
import asyncio

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# CACHE MODELS
# ============================================================================

@dataclass
class CacheEntry:
    """Single cache entry with metadata."""
    key: str
    value: Any
    created_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime = None
    hit_count: int = 0
    last_accessed: datetime = field(default_factory=datetime.now)
    size_bytes: int = 0
    entry_type: str = "response"  # response, query, enrichment

    def is_expired(self) -> bool:
        """Check if entry has expired."""
        if not self.expires_at:
            return False
        return datetime.now() > self.expires_at

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "key": self.key,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "hit_count": self.hit_count,
            "last_accessed": self.last_accessed.isoformat(),
            "size_bytes": self.size_bytes,
            "entry_type": self.entry_type
        }

    def to_document(self) -> str:
        """Serialize value as document."""
        if isinstance(self.value, str):
            return self.value
        return json.dumps(self.value, default=str)

@dataclass
class CacheStats:
    """Cache performance statistics."""
    total_entries: int = 0
    total_hits: int = 0
    total_misses: int = 0
    total_evictions: int = 0
    total_size_bytes: int = 0
    avg_hit_time_ms: float = 0
    hit_rate: float = 0

    def record_hit(self, time_ms: float):
        """Record cache hit."""
        self.total_hits += 1
        # Update rolling average
        self.avg_hit_time_ms = (
            (self.avg_hit_time_ms * (self.total_hits - 1) + time_ms)
            / self.total_hits
        )
        self._update_hit_rate()

    def record_miss(self):
        """Record cache miss."""
        self.total_misses += 1
        self._update_hit_rate()

    def _update_hit_rate(self):
        """Update hit rate percentage."""
        total = self.total_hits + self.total_misses
        self.hit_rate = (self.total_hits / total * 100) if total > 0 else 0

# ============================================================================
# CACHE COLLECTION
# ============================================================================

class CacheCollection:
    """
    High-performance caching layer in ChromaDB.

    Provides fast key-value caching with TTL support,
    automatic cleanup, and performance metrics.
    """

    def __init__(self,
                 db_manager: ChromaDBManager,
                 max_size_mb: int = 100,
                 default_ttl: int = 300):
        """
        Initialize cache collection.

        @param db_manager: ChromaDB manager
        @param max_size_mb: Maximum cache size in MB
        @param default_ttl: Default TTL in seconds
        """
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "response_cache"
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self.default_ttl = default_ttl
        self.stats = CacheStats()
        self.cleanup_task = None

    async def initialize(self):
        """Initialize collection and start cleanup."""
        self.collection = await self.db_manager.get_collection(self.collection_name)

        # Start cleanup task
        self.cleanup_task = asyncio.create_task(self._cleanup_expired())

        logger.info(
            "Cache collection initialized",
            extra={
                "max_size_mb": self.max_size_bytes / (1024 * 1024),
                "default_ttl": self.default_ttl
            }
        )

    async def get(self, key: str) -> Optional[Any]:
        """
        Get cached value by key.

        @param key: Cache key
        @return: Cached value or None
        """
        start_time = datetime.now()

        # Hash key for ChromaDB ID
        key_hash = hashlib.md5(key.encode()).hexdigest()

        try:
            result = await self.collection.get(
                ids=[key_hash],
                include=["documents", "metadatas"]
            )

            if not result.ids:
                self.stats.record_miss()
                logger.debug(f"Cache miss: {key}")
                return None

            metadata = result.metadatas[0]

            # Check expiry
            if metadata.get("expires_at"):
                expires_at = datetime.fromisoformat(metadata["expires_at"])
                if datetime.now() > expires_at:
                    # Expired - delete and return miss
                    await self.delete(key)
                    self.stats.record_miss()
                    logger.debug(f"Cache expired: {key}")
                    return None

            # Update hit count and last accessed
            await self.collection.update(
                ids=[key_hash],
                metadatas=[{
                    **metadata,
                    "hit_count": metadata.get("hit_count", 0) + 1,
                    "last_accessed": datetime.now().isoformat()
                }]
            )

            # Deserialize value
            document = result.documents[0]
            try:
                value = json.loads(document)
            except json.JSONDecodeError:
                value = document  # String value

            # Record hit
            elapsed_ms = (datetime.now() - start_time).total_seconds() * 1000
            self.stats.record_hit(elapsed_ms)

            logger.debug(
                f"Cache hit: {key}",
                extra={"key": key, "elapsed_ms": elapsed_ms}
            )

            return value

        except Exception as e:
            logger.error(f"Cache get error for {key}: {e}")
            self.stats.record_miss()
            return None

    async def set(self,
                  key: str,
                  value: Any,
                  ttl_seconds: Optional[int] = None,
                  entry_type: str = "response") -> bool:
        """
        Set cache value with optional TTL.

        @param key: Cache key
        @param value: Value to cache
        @param ttl_seconds: TTL override
        @param entry_type: Type of cache entry
        @return: Success status
        """
        try:
            # Create cache entry
            ttl = ttl_seconds or self.default_ttl
            expires_at = datetime.now() + timedelta(seconds=ttl) if ttl > 0 else None

            # Serialize value
            if isinstance(value, str):
                document = value
            else:
                document = json.dumps(value, default=str)

            size_bytes = len(document.encode())

            # Check size limit
            if await self._check_size_limit(size_bytes):
                await self._evict_lru()

            # Hash key for ID
            key_hash = hashlib.md5(key.encode()).hexdigest()

            # Store in ChromaDB
            await self.collection.upsert(
                ids=[key_hash],
                documents=[document],
                metadatas=[{
                    "key": key,
                    "created_at": datetime.now().isoformat(),
                    "expires_at": expires_at.isoformat() if expires_at else None,
                    "hit_count": 0,
                    "last_accessed": datetime.now().isoformat(),
                    "size_bytes": size_bytes,
                    "entry_type": entry_type
                }]
            )

            self.stats.total_entries += 1
            self.stats.total_size_bytes += size_bytes

            logger.debug(
                f"Cache set: {key}",
                extra={
                    "key": key,
                    "ttl": ttl,
                    "size_bytes": size_bytes,
                    "type": entry_type
                }
            )

            return True

        except Exception as e:
            logger.error(f"Cache set error for {key}: {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete cache entry."""
        try:
            key_hash = hashlib.md5(key.encode()).hexdigest()
            await self.collection.delete(ids=[key_hash])
            self.stats.total_entries -= 1
            logger.debug(f"Cache delete: {key}")
            return True
        except Exception as e:
            logger.error(f"Cache delete error for {key}: {e}")
            return False

    async def clear(self) -> bool:
        """Clear all cache entries."""
        try:
            # Get all IDs
            results = await self.collection.get()
            if results.ids:
                await self.collection.delete(ids=results.ids)

            self.stats = CacheStats()
            logger.info("Cache cleared")
            return True
        except Exception as e:
            logger.error(f"Cache clear error: {e}")
            return False

    async def _check_size_limit(self, new_size: int) -> bool:
        """Check if adding new entry exceeds size limit."""
        return (self.stats.total_size_bytes + new_size) > self.max_size_bytes

    async def _evict_lru(self):
        """Evict least recently used entries."""
        # Get entries sorted by last_accessed
        results = await self.collection.get(
            include=["metadatas"]
        )

        if not results.ids:
            return

        # Sort by last_accessed
        entries = []
        for i, metadata in enumerate(results.metadatas):
            entries.append((
                results.ids[i],
                datetime.fromisoformat(metadata["last_accessed"]),
                metadata["size_bytes"]
            ))

        entries.sort(key=lambda x: x[1])  # Sort by last_accessed

        # Evict oldest 10%
        evict_count = max(1, len(entries) // 10)
        for i in range(evict_count):
            await self.collection.delete(ids=[entries[i][0]])
            self.stats.total_size_bytes -= entries[i][2]
            self.stats.total_evictions += 1

        logger.info(f"Evicted {evict_count} LRU cache entries")

    async def _cleanup_expired(self):
        """Background task to clean expired entries."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute

                # Find expired entries
                now = datetime.now()
                results = await self.collection.get(
                    include=["metadatas"]
                )

                expired_ids = []
                for i, metadata in enumerate(results.metadatas or []):
                    if metadata.get("expires_at"):
                        expires_at = datetime.fromisoformat(metadata["expires_at"])
                        if now > expires_at:
                            expired_ids.append(results.ids[i])

                # Delete expired
                if expired_ids:
                    await self.collection.delete(ids=expired_ids)
                    self.stats.total_entries -= len(expired_ids)
                    logger.info(f"Cleaned {len(expired_ids)} expired cache entries")

            except Exception as e:
                logger.error(f"Cache cleanup error: {e}")

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "total_entries": self.stats.total_entries,
            "total_hits": self.stats.total_hits,
            "total_misses": self.stats.total_misses,
            "hit_rate": f"{self.stats.hit_rate:.2f}%",
            "avg_hit_time_ms": f"{self.stats.avg_hit_time_ms:.2f}",
            "total_evictions": self.stats.total_evictions,
            "size_mb": self.stats.total_size_bytes / (1024 * 1024)
        }
