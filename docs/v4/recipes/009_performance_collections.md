# Recipe 009: Performance Collections - Cache, Analytics, Queue

## Overview

**Purpose**: Implement performance-critical collections for caching, analytics tracking, and job queue management to ensure sub-200ms response times and comprehensive system observability.

**Key Innovation**: Unified performance layer in ChromaDB eliminating the need for Redis, with automatic TTL management and real-time analytics.

## Architecture Context

From ARCHITECTURE_SUMMARY.md:

- Response cache with 5-minute TTL for instant responses
- Analytics collection for usage tracking and cost optimization
- Enrichment queue as job tracker (actual queue in Recipe 002)
- All in ChromaDB for operational simplicity

## Prerequisites

- Recipe 006 (ChromaDB Foundation) completed
- Recipe 002 (Queue System) for job coordination

## Location

Create these files:

```
de_onderbuik_v4/
├── core/
│   ├── collections/
│   │   ├── cache_collection.py         # Response caching (200 lines)
│   │   ├── analytics_collection.py     # Usage analytics (250 lines)
│   │   └── queue_tracker_collection.py # Job tracking (200 lines)
│   ├── performance/
│   │   ├── __init__.py
│   │   ├── cache_manager.py           # Cache orchestration (200 lines)
│   │   └── analytics_tracker.py       # Analytics aggregation (200 lines)
```

## Implementation Instructions

### Step 1: Implement Response Cache Collection

Create `core/collections/cache_collection.py`:

```python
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
```

### Step 2: Implement Analytics Collection

Create `core/collections/analytics_collection.py`:

```python
"""
Analytics Collection - Usage Tracking and Insights

Purpose:
    Tracks all system usage for performance monitoring,
    cost optimization, and user behavior analysis.

Critical Components:
    - AnalyticsCollection: Event storage and queries
    - AnalyticsEvent: Standardized event structure
    - MetricsAggregator: Real-time aggregations

Navigation Guide:
    1. Event model definition (lines 40-120)
    2. Event recording (lines 121-200)
    3. Query and aggregation (lines 201-300)
    4. Cost tracking (lines 301-350)

Design Decisions:
    - Event-based tracking for flexibility
    - Pre-aggregated metrics for speed
    - Cost tracking per user/organizer
    - Trade-off: Storage vs query flexibility

Dependencies:
    - Used by: All components for tracking
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    analytics = AnalyticsCollection(db_manager)

    await analytics.record_event(
        event_type="query",
        user_id="usr_123",
        metadata={"query": "jazz tonight", "results": 5},
        cost=0.001
    )

    stats = await analytics.get_user_stats("usr_123")

Performance Notes:
    - Event recording: <20ms
    - Aggregation query: <100ms
    - Daily rollup: <500ms for 10K events
"""

from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta, date
from enum import Enum
from dataclasses import dataclass
from decimal import Decimal
import json

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# ANALYTICS MODELS
# ============================================================================

class EventType(str, Enum):
    """Types of analytics events."""
    QUERY = "query"
    INGESTION = "ingestion"
    ENRICHMENT = "enrichment"
    CACHE_HIT = "cache_hit"
    CACHE_MISS = "cache_miss"
    ERROR = "error"
    SESSION_START = "session_start"
    SESSION_END = "session_end"
    API_CALL = "api_call"

@dataclass
class AnalyticsEvent:
    """Single analytics event."""
    id: str
    timestamp: datetime
    event_type: EventType

    # User/Organizer tracking
    user_id: Optional[str] = None
    organizer_id: Optional[str] = None
    session_id: Optional[str] = None

    # Event details
    metadata: Dict[str, Any] = None

    # Performance metrics
    duration_ms: Optional[float] = None

    # Cost tracking
    cost: Decimal = Decimal("0.00")

    # Error tracking
    error_type: Optional[str] = None
    error_message: Optional[str] = None

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "event_type": self.event_type.value,
            "user_id": self.user_id,
            "organizer_id": self.organizer_id,
            "session_id": self.session_id,
            "duration_ms": self.duration_ms,
            "cost": float(self.cost),
            "error_type": self.error_type,
            "date": self.timestamp.date().isoformat()  # For daily aggregation
        }

    def to_document(self) -> str:
        """Serialize event data."""
        data = {
            "event_type": self.event_type.value,
            "metadata": self.metadata or {},
            "error_message": self.error_message
        }
        return json.dumps(data, default=str)

@dataclass
class UserStats:
    """Aggregated user statistics."""
    user_id: str
    total_queries: int = 0
    total_sessions: int = 0
    total_cost: Decimal = Decimal("0.00")
    avg_session_duration_min: float = 0
    favorite_categories: List[str] = None
    last_active: Optional[datetime] = None

@dataclass
class SystemMetrics:
    """System-wide metrics."""
    total_events: int = 0
    unique_users: int = 0
    total_queries: int = 0
    total_cost: Decimal = Decimal("0.00")
    avg_response_time_ms: float = 0
    error_rate: float = 0
    cache_hit_rate: float = 0

# ============================================================================
# ANALYTICS COLLECTION
# ============================================================================

class AnalyticsCollection:
    """
    Comprehensive analytics tracking and reporting.

    Records all system events for monitoring, optimization,
    and business intelligence with real-time aggregations.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize analytics collection."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "analytics"

    async def initialize(self):
        """Initialize collection."""
        self.collection = await self.db_manager.get_collection(self.collection_name)
        logger.info("Analytics collection initialized")

    async def record_event(self,
                          event_type: EventType,
                          user_id: Optional[str] = None,
                          organizer_id: Optional[str] = None,
                          session_id: Optional[str] = None,
                          metadata: Optional[Dict] = None,
                          duration_ms: Optional[float] = None,
                          cost: float = 0.0,
                          error: Optional[Exception] = None) -> str:
        """
        Record analytics event.

        @param event_type: Type of event
        @param user_id: User identifier
        @param organizer_id: Organizer identifier
        @param session_id: Session identifier
        @param metadata: Event-specific data
        @param duration_ms: Operation duration
        @param cost: Operation cost
        @param error: Error if occurred
        @return: Event ID
        """
        event_id = f"evt_{datetime.now().timestamp()}"

        event = AnalyticsEvent(
            id=event_id,
            timestamp=datetime.now(),
            event_type=event_type,
            user_id=user_id,
            organizer_id=organizer_id,
            session_id=session_id,
            metadata=metadata,
            duration_ms=duration_ms,
            cost=Decimal(str(cost)),
            error_type=type(error).__name__ if error else None,
            error_message=str(error) if error else None
        )

        # Store in ChromaDB
        await self.collection.add(
            ids=[event.id],
            documents=[event.to_document()],
            metadatas=[event.to_metadata()]
        )

        # Log significant events
        if event_type in [EventType.ERROR, EventType.ENRICHMENT]:
            logger.info(
                f"Analytics event: {event_type.value}",
                extra={
                    "event_id": event_id,
                    "user_id": user_id,
                    "cost": float(cost),
                    "duration_ms": duration_ms
                }
            )

        return event_id

    async def get_user_stats(self,
                           user_id: str,
                           days: int = 30) -> UserStats:
        """
        Get user statistics for period.

        @param user_id: User identifier
        @param days: Days to look back
        @return: User statistics
        """
        start_date = datetime.now() - timedelta(days=days)

        # Query user events
        results = await self.collection.get(
            where={
                "user_id": user_id,
                "timestamp": {"$gte": start_date.isoformat()}
            },
            include=["metadatas", "documents"]
        )

        stats = UserStats(user_id=user_id)

        if results.ids:
            # Aggregate metrics
            for metadata in results.metadatas:
                if metadata["event_type"] == EventType.QUERY.value:
                    stats.total_queries += 1
                if metadata["event_type"] == EventType.SESSION_START.value:
                    stats.total_sessions += 1
                stats.total_cost += Decimal(str(metadata.get("cost", 0)))

            # Last active
            timestamps = [
                datetime.fromisoformat(m["timestamp"])
                for m in results.metadatas
            ]
            stats.last_active = max(timestamps) if timestamps else None

        return stats

    async def get_system_metrics(self,
                                hours: int = 24) -> SystemMetrics:
        """
        Get system-wide metrics.

        @param hours: Hours to look back
        @return: System metrics
        """
        start_time = datetime.now() - timedelta(hours=hours)

        # Query all events in period
        results = await self.collection.get(
            where={
                "timestamp": {"$gte": start_time.isoformat()}
            },
            include=["metadatas"]
        )

        metrics = SystemMetrics()

        if results.ids:
            metrics.total_events = len(results.ids)

            # Aggregate by type
            unique_users = set()
            total_cost = Decimal("0")
            response_times = []
            error_count = 0
            cache_hits = 0
            cache_total = 0

            for metadata in results.metadatas:
                if metadata.get("user_id"):
                    unique_users.add(metadata["user_id"])

                if metadata["event_type"] == EventType.QUERY.value:
                    metrics.total_queries += 1

                if metadata.get("duration_ms"):
                    response_times.append(metadata["duration_ms"])

                if metadata["event_type"] == EventType.ERROR.value:
                    error_count += 1

                if metadata["event_type"] == EventType.CACHE_HIT.value:
                    cache_hits += 1
                    cache_total += 1
                elif metadata["event_type"] == EventType.CACHE_MISS.value:
                    cache_total += 1

                total_cost += Decimal(str(metadata.get("cost", 0)))

            metrics.unique_users = len(unique_users)
            metrics.total_cost = total_cost

            if response_times:
                metrics.avg_response_time_ms = sum(response_times) / len(response_times)

            if metrics.total_events > 0:
                metrics.error_rate = (error_count / metrics.total_events) * 100

            if cache_total > 0:
                metrics.cache_hit_rate = (cache_hits / cache_total) * 100

        return metrics

    async def get_cost_breakdown(self,
                                organizer_id: Optional[str] = None,
                                days: int = 30) -> Dict[str, Any]:
        """
        Get cost breakdown by operation type.

        @param organizer_id: Filter by organizer
        @param days: Days to analyze
        @return: Cost breakdown
        """
        start_date = datetime.now() - timedelta(days=days)

        where_clause = {
            "timestamp": {"$gte": start_date.isoformat()}
        }
        if organizer_id:
            where_clause["organizer_id"] = organizer_id

        results = await self.collection.get(
            where=where_clause,
            include=["metadatas"]
        )

        breakdown = {
            EventType.QUERY.value: Decimal("0"),
            EventType.ENRICHMENT.value: Decimal("0"),
            EventType.API_CALL.value: Decimal("0"),
            "total": Decimal("0"),
            "daily_average": Decimal("0")
        }

        for metadata in results.metadatas or []:
            cost = Decimal(str(metadata.get("cost", 0)))
            event_type = metadata["event_type"]

            if event_type in breakdown:
                breakdown[event_type] += cost
            breakdown["total"] += cost

        breakdown["daily_average"] = breakdown["total"] / days if days > 0 else Decimal("0")

        # Convert to float for JSON serialization
        return {k: float(v) if isinstance(v, Decimal) else v
                for k, v in breakdown.items()}
```

### Step 3: Implement Queue Tracker Collection

Create `core/collections/queue_tracker_collection.py`:

```python
"""
Queue Tracker Collection - Job Status Tracking

Purpose:
    Tracks job status for the enrichment queue, providing
    visibility into background processing and job lifecycle.

Critical Components:
    - QueueTrackerCollection: Job status storage
    - JobStatus: Job lifecycle tracking
    - QueueMetrics: Queue performance metrics

Navigation Guide:
    1. Job status model (lines 40-100)
    2. Status tracking (lines 101-180)
    3. Queue metrics (lines 181-250)

Design Decisions:
    - Separate from actual queue for persistence
    - Track complete job history
    - Monitor queue health metrics
    - Trade-off: Duplication vs observability

Dependencies:
    - Used by: Queue system, monitoring
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    tracker = QueueTrackerCollection(db_manager)

    await tracker.track_job(
        job_id="job_123",
        job_type="enrichment",
        status="processing"
    )

    metrics = await tracker.get_queue_metrics()

Performance Notes:
    - Status update: <20ms
    - Metrics query: <100ms
    - History retrieval: <50ms
"""

from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass
import json

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# JOB STATUS MODELS
# ============================================================================

class JobStatusEnum(str, Enum):
    """Job lifecycle states."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    DEAD_LETTER = "dead_letter"

@dataclass
class JobTracking:
    """Job tracking information."""
    job_id: str
    job_type: str  # extraction, enrichment, etc.
    status: JobStatusEnum

    # Lifecycle timestamps
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Job details
    input_data: Dict[str, Any] = None
    output_data: Dict[str, Any] = None
    error: Optional[str] = None

    # Performance
    processing_time_ms: Optional[float] = None
    retry_count: int = 0

    # Cost tracking
    cost: float = 0.0

    # Related entities
    organizer_id: Optional[str] = None
    event_id: Optional[str] = None

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "processing_time_ms": self.processing_time_ms,
            "retry_count": self.retry_count,
            "cost": self.cost,
            "organizer_id": self.organizer_id,
            "event_id": self.event_id,
            "has_error": self.error is not None
        }

    def to_document(self) -> str:
        """Serialize job data."""
        data = {
            "input": self.input_data,
            "output": self.output_data,
            "error": self.error
        }
        return json.dumps(data, default=str)

@dataclass
class QueueMetrics:
    """Queue performance metrics."""
    total_jobs: int = 0
    pending_jobs: int = 0
    processing_jobs: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0

    avg_processing_time_ms: float = 0
    avg_queue_time_ms: float = 0

    success_rate: float = 0
    retry_rate: float = 0

    total_cost: float = 0

# ============================================================================
# QUEUE TRACKER COLLECTION
# ============================================================================

class QueueTrackerCollection:
    """
    Tracks job status for observability and debugging.

    Maintains complete job history and queue metrics
    for monitoring background processing performance.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize queue tracker."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "enrichment_queue"

    async def initialize(self):
        """Initialize collection."""
        self.collection = await self.db_manager.get_collection(self.collection_name)
        logger.info("Queue tracker collection initialized")

    async def track_job(self,
                       job_id: str,
                       job_type: str,
                       status: JobStatusEnum,
                       input_data: Optional[Dict] = None,
                       output_data: Optional[Dict] = None,
                       error: Optional[str] = None,
                       cost: float = 0.0,
                       organizer_id: Optional[str] = None,
                       event_id: Optional[str] = None) -> bool:
        """
        Track or update job status.

        @param job_id: Unique job identifier
        @param job_type: Type of job
        @param status: Current status
        @param input_data: Job input
        @param output_data: Job output
        @param error: Error message if failed
        @param cost: Processing cost
        @param organizer_id: Related organizer
        @param event_id: Related event
        @return: Success status
        """
        try:
            # Check if job exists
            existing = await self.collection.get(
                ids=[job_id],
                include=["metadatas", "documents"]
            )

            if existing.ids:
                # Update existing job
                metadata = existing.metadatas[0]
                doc_data = json.loads(existing.documents[0])

                # Update timestamps based on status
                if status == JobStatusEnum.PROCESSING and not metadata.get("started_at"):
                    metadata["started_at"] = datetime.now().isoformat()

                if status in [JobStatusEnum.COMPLETED, JobStatusEnum.FAILED]:
                    metadata["completed_at"] = datetime.now().isoformat()

                    # Calculate processing time
                    if metadata.get("started_at"):
                        started = datetime.fromisoformat(metadata["started_at"])
                        processing_time = (datetime.now() - started).total_seconds() * 1000
                        metadata["processing_time_ms"] = processing_time

                metadata["status"] = status.value
                metadata["cost"] = cost

                if error:
                    doc_data["error"] = error
                    metadata["has_error"] = True

                if output_data:
                    doc_data["output"] = output_data

                await self.collection.update(
                    ids=[job_id],
                    metadatas=[metadata],
                    documents=[json.dumps(doc_data, default=str)]
                )

            else:
                # Create new job tracking
                job = JobTracking(
                    job_id=job_id,
                    job_type=job_type,
                    status=status,
                    created_at=datetime.now(),
                    input_data=input_data,
                    output_data=output_data,
                    error=error,
                    cost=cost,
                    organizer_id=organizer_id,
                    event_id=event_id
                )

                if status == JobStatusEnum.PROCESSING:
                    job.started_at = datetime.now()

                await self.collection.add(
                    ids=[job.job_id],
                    documents=[job.to_document()],
                    metadatas=[job.to_metadata()]
                )

            logger.info(
                f"Job tracked: {job_id}",
                extra={
                    "job_id": job_id,
                    "status": status.value,
                    "type": job_type
                }
            )

            return True

        except Exception as e:
            logger.error(f"Failed to track job {job_id}: {e}")
            return False

    async def get_job_status(self, job_id: str) -> Optional[JobTracking]:
        """Get job status by ID."""
        result = await self.collection.get(
            ids=[job_id],
            include=["metadatas", "documents"]
        )

        if not result.ids:
            return None

        # Reconstruct JobTracking
        # (Implementation details...)

        return job

    async def get_queue_metrics(self, hours: int = 24) -> QueueMetrics:
        """
        Get queue performance metrics.

        @param hours: Hours to look back
        @return: Queue metrics
        """
        start_time = datetime.now() - timedelta(hours=hours)

        results = await self.collection.get(
            where={
                "created_at": {"$gte": start_time.isoformat()}
            },
            include=["metadatas"]
        )

        metrics = QueueMetrics()

        if results.ids:
            metrics.total_jobs = len(results.ids)

            processing_times = []
            queue_times = []
            retry_count = 0

            for metadata in results.metadatas:
                status = metadata["status"]

                if status == JobStatusEnum.PENDING.value:
                    metrics.pending_jobs += 1
                elif status == JobStatusEnum.PROCESSING.value:
                    metrics.processing_jobs += 1
                elif status == JobStatusEnum.COMPLETED.value:
                    metrics.completed_jobs += 1
                elif status == JobStatusEnum.FAILED.value:
                    metrics.failed_jobs += 1

                if metadata.get("processing_time_ms"):
                    processing_times.append(metadata["processing_time_ms"])

                if metadata.get("retry_count", 0) > 0:
                    retry_count += 1

                metrics.total_cost += metadata.get("cost", 0)

            # Calculate averages
            if processing_times:
                metrics.avg_processing_time_ms = sum(processing_times) / len(processing_times)

            total_finished = metrics.completed_jobs + metrics.failed_jobs
            if total_finished > 0:
                metrics.success_rate = (metrics.completed_jobs / total_finished) * 100

            if metrics.total_jobs > 0:
                metrics.retry_rate = (retry_count / metrics.total_jobs) * 100

        return metrics
```

## Validation Checklist

- [ ] Cache provides <10ms response times
- [ ] TTL cleanup runs automatically
- [ ] Analytics tracks all events
- [ ] Cost tracking accurate per user/organizer
- [ ] Queue metrics reflect job status
- [ ] LRU eviction works when cache full
- [ ] All collections integrate with ChromaDB
- [ ] Comprehensive logging throughout
- [ ] All files under 300 lines

## Testing Requirements

```python
"""Test performance collections."""

import pytest
from datetime import datetime
import asyncio

@pytest.mark.asyncio
async def test_cache_operations():
    """Test cache with TTL."""
    cache = CacheCollection(db_manager)
    await cache.initialize()

    # Set cache entry
    await cache.set("test_key", {"data": "value"}, ttl_seconds=2)

    # Get should work immediately
    result = await cache.get("test_key")
    assert result == {"data": "value"}

    # Wait for expiry
    await asyncio.sleep(3)

    # Should be expired
    result = await cache.get("test_key")
    assert result is None

    # Check stats
    stats = cache.get_stats()
    assert stats["total_hits"] == 1
    assert stats["total_misses"] == 1

@pytest.mark.asyncio
async def test_analytics_tracking():
    """Test analytics event recording."""
    analytics = AnalyticsCollection(db_manager)
    await analytics.initialize()

    # Record events
    event_id = await analytics.record_event(
        EventType.QUERY,
        user_id="usr_test",
        metadata={"query": "test"},
        duration_ms=150.5,
        cost=0.002
    )

    assert event_id

    # Get user stats
    stats = await analytics.get_user_stats("usr_test")
    assert stats.total_queries == 1
    assert float(stats.total_cost) == 0.002

    # Get system metrics
    metrics = await analytics.get_system_metrics(hours=1)
    assert metrics.total_events >= 1
```

## Expected Outcomes

1. **Sub-10ms Cache**: Instant responses for repeated queries
2. **Complete Analytics**: Every interaction tracked
3. **Cost Visibility**: Real-time cost tracking
4. **Queue Observability**: Complete job lifecycle visibility
5. **Auto-Cleanup**: Expired data removed automatically

## Next Steps

After completing Recipe 009:

1. Proceed to Recipe 010 (Unified Search Engine)
2. Implement dashboard for analytics
3. Add cost alerts and budgets
4. Create performance monitoring

---

_"What gets measured gets managed."_
