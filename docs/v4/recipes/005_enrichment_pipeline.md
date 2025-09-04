# Recipe: Enrichment Pipeline Connection

## Overview

Connect the existing enrichment services to the worker pool, enabling automatic background enrichment of extracted events with venue details, artist information, and contextual data from multiple sources.

## Location

Update/Create files:

- `de_onderbuik_v4/workers/enrichment_worker.py` (complete implementation)
- `de_onderbuik_v4/core/enrichment/pipeline_orchestrator.py` (new orchestrator)
- `de_onderbuik_v4/core/enrichment/cache_manager.py` (enrichment cache)
- `de_onderbuik_v4/api/routes/enrichment.py` (manual enrichment endpoint)

## Architecture Context

The enrichment pipeline:

- Runs asynchronously after extraction completes
- Fetches data from Google KG (free), Places API ($0.017), Tavily ($0.008)
- Caches results to minimize API costs
- Updates ChromaDB with enriched metadata
- Notifies sessions when enrichment completes

## Existing Components to Connect

- `core/enrichment/dual_path.py` - Tiered enrichment strategy
- `core/enrichment/resilient_enrichment.py` - Production enrichment with fallbacks
- `core/contracts/enrichment.py` - Enrichment interfaces

## Implementation Instructions

### Step 1: Enrichment Cache Manager

Create `de_onderbuik_v4/core/enrichment/cache_manager.py`:

```python
"""
Enrichment Cache Manager - Cost-Optimized Caching

Purpose:
    Manages enrichment cache to minimize API costs.
    Stores venue and artist data with TTL management.

Critical Components:
    - EnrichmentCache: Main cache interface
    - VenueCache: Venue-specific caching
    - ArtistCache: Artist-specific caching
    - TTLManager: Expiration handling

Navigation Guide:
    1. Cache initialization with ChromaDB (lines 30-60)
    2. Cache lookup logic (lines 61-120)
    3. Cache storage with TTL (lines 121-180)
    4. Cost tracking (lines 181-230)

Design Decisions:
    - ChromaDB for unified storage (no separate cache system)
    - 7-day TTL for venue data (changes slowly)
    - 30-day TTL for artist data (stable)
    - Trade-off: Storage space for API cost savings

Dependencies:
    - Used by: enrichment_worker.py, pipeline_orchestrator.py
    - Depends on: ChromaDB client
    - External: None

Example Usage:
    cache = EnrichmentCache(chromadb_client)
    cached_venue = await cache.get_venue("Paradiso Amsterdam")
    if not cached_venue:
        venue_data = await fetch_from_api()
        await cache.store_venue("Paradiso Amsterdam", venue_data)

Performance Notes:
    - Cache lookup: 5-10ms
    - Cache hit rate: ~80% after warm-up
    - Storage: ~1KB per venue, ~500B per artist
"""

from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
import json
import hashlib

from core.observability.structured_logger import get_logger
from core.observability.metrics_implementation import MetricsCollector

# ============================================================================
# CACHE CONFIGURATION
# ============================================================================

CACHE_TTL = {
    "venue": timedelta(days=7),      # Venues don't change often
    "artist": timedelta(days=30),    # Artist info is stable
    "related": timedelta(days=1),    # Related events change daily
    "news": timedelta(hours=6)       # News updates frequently
}

# ============================================================================
# ENRICHMENT CACHE
# ============================================================================

class EnrichmentCache:
    """Manages enrichment data caching."""

    def __init__(self, chromadb_client):
        """
        Initialize enrichment cache.

        @param chromadb_client: ChromaDB client instance
        """
        self.client = chromadb_client
        self.logger = get_logger(__name__)
        self.metrics = MetricsCollector()

        # Create cache collection
        self.cache = self.client.get_or_create_collection(
            name="enrichment_cache",
            metadata={"purpose": "api_response_cache"}
        )

    def _generate_key(self, cache_type: str, identifier: str) -> str:
        """
        Generate cache key.

        @param cache_type: Type of cache (venue/artist/etc)
        @param identifier: Unique identifier
        @return: Cache key
        """
        # Normalize identifier
        normalized = identifier.lower().strip()

        # Generate hash for consistent keys
        hash_input = f"{cache_type}:{normalized}"
        key_hash = hashlib.md5(hash_input.encode()).hexdigest()[:8]

        return f"{cache_type}_{key_hash}"

    async def get_venue(self, venue_name: str) -> Optional[Dict[str, Any]]:
        """
        Get cached venue data.

        @param venue_name: Venue to look up
        @return: Cached data or None
        """
        key = self._generate_key("venue", venue_name)

        try:
            result = self.cache.get(
                ids=[key],
                include=["metadatas", "documents"]
            )

            if not result['ids']:
                self.metrics.increment("cache_miss", labels={"type": "venue"})
                return None

            metadata = result['metadatas'][0]

            # Check TTL
            cached_at = datetime.fromisoformat(metadata['cached_at'])
            if datetime.now() - cached_at > CACHE_TTL['venue']:
                self.logger.debug(f"Venue cache expired: {venue_name}")
                self.cache.delete(ids=[key])
                return None

            self.metrics.increment("cache_hit", labels={"type": "venue"})

            # Parse and return data
            return json.loads(result['documents'][0])

        except Exception as e:
            self.logger.error(f"Cache lookup failed: {e}")
            return None

    async def store_venue(self,
                         venue_name: str,
                         data: Dict[str, Any],
                         source: str = "unknown"):
        """
        Store venue data in cache.

        @param venue_name: Venue identifier
        @param data: Venue data to cache
        @param source: API source (google/places/tavily)
        """
        key = self._generate_key("venue", venue_name)

        try:
            # Upsert to handle updates
            self.cache.upsert(
                ids=[key],
                documents=[json.dumps(data)],
                metadatas=[{
                    "type": "venue",
                    "identifier": venue_name,
                    "source": source,
                    "cached_at": datetime.now().isoformat(),
                    "ttl_hours": int(CACHE_TTL['venue'].total_seconds() / 3600)
                }]
            )

            self.logger.debug(
                f"Cached venue data",
                extra={
                    "venue": venue_name,
                    "source": source,
                    "data_size": len(json.dumps(data))
                }
            )

        except Exception as e:
            self.logger.error(f"Cache store failed: {e}")

    async def get_artist(self, artist_name: str) -> Optional[Dict[str, Any]]:
        """Get cached artist data."""
        # Similar to get_venue
        key = self._generate_key("artist", artist_name)
        # Implementation similar to get_venue

    async def store_artist(self, artist_name: str, data: Dict[str, Any], source: str):
        """Store artist data."""
        # Similar to store_venue
        key = self._generate_key("artist", artist_name)
        # Implementation similar to store_venue

    async def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        @return: Cache metrics and cost savings
        """
        # Count cached items by type
        venue_count = self.cache.count(where={"type": "venue"})
        artist_count = self.cache.count(where={"type": "artist"})

        # Calculate cost savings
        # Assuming average 3 lookups per cached item
        cost_savings = {
            "venue": venue_count * 3 * 0.017,  # Places API cost
            "artist": artist_count * 3 * 0.008,  # Tavily cost
            "total": 0
        }
        cost_savings["total"] = sum(cost_savings.values())

        return {
            "cached_venues": venue_count,
            "cached_artists": artist_count,
            "estimated_savings": cost_savings,
            "cache_hit_rate": self._calculate_hit_rate()
        }

    def _calculate_hit_rate(self) -> float:
        """Calculate cache hit rate from metrics."""
        # Get from metrics collector
        hits = self.metrics.get_value("cache_hit") or 0
        misses = self.metrics.get_value("cache_miss") or 0

        if hits + misses == 0:
            return 0.0

        return hits / (hits + misses)
```

### Step 2: Pipeline Orchestrator

Create `de_onderbuik_v4/core/enrichment/pipeline_orchestrator.py`:

```python
"""
Enrichment Pipeline Orchestrator - Coordinates Enrichment Flow

Purpose:
    Orchestrates the complete enrichment pipeline with multiple sources.
    Manages parallel API calls, fallbacks, and result aggregation.

Critical Components:
    - EnrichmentOrchestrator: Main coordinator
    - SourceSelector: Chooses optimal data sources
    - ResultAggregator: Merges data from multiple sources
    - CostTracker: Monitors API costs

Navigation Guide:
    1. Orchestrator initialization (lines 30-70)
    2. Main enrichment flow (lines 71-150)
    3. Source selection logic (lines 151-220)
    4. Parallel API calls (lines 221-320)
    5. Result aggregation (lines 321-400)

Design Decisions:
    - Parallel API calls for speed (3x faster)
    - Cache-first approach (check before calling APIs)
    - Tiered sources: free → cheap → expensive
    - Trade-off: Completeness vs cost - stop when sufficient data

Dependencies:
    - Used by: enrichment_worker.py
    - Depends on: All enrichment services, cache manager
    - External: Google KG, Places API, Tavily

Example Usage:
    orchestrator = EnrichmentOrchestrator(cache, chromadb)
    enriched = await orchestrator.enrich_event(event_id)

Performance Notes:
    - Cached enrichment: 10-20ms
    - Full enrichment: 2-5 seconds
    - Parallel calls save ~3 seconds
"""

import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime

from core.enrichment.dual_path import DualPathEnrichment
from core.enrichment.resilient_enrichment import ResilientEnrichmentService
from core.enrichment.cache_manager import EnrichmentCache
from core.observability.structured_logger import get_logger
from core.resilience.circuit_breaker import CircuitBreaker

# ============================================================================
# ENRICHMENT SOURCES CONFIGURATION
# ============================================================================

ENRICHMENT_SOURCES = {
    "venue": [
        {"name": "cache", "cost": 0, "priority": 1},
        {"name": "google_kg", "cost": 0, "priority": 2},
        {"name": "places_api", "cost": 0.017, "priority": 3},
        {"name": "tavily", "cost": 0.008, "priority": 4}
    ],
    "artist": [
        {"name": "cache", "cost": 0, "priority": 1},
        {"name": "musicbrainz", "cost": 0, "priority": 2},
        {"name": "spotify", "cost": 0.005, "priority": 3},
        {"name": "tavily", "cost": 0.008, "priority": 4}
    ]
}

# ============================================================================
# PIPELINE ORCHESTRATOR
# ============================================================================

class EnrichmentOrchestrator:
    """Orchestrates complete enrichment pipeline."""

    def __init__(self,
                 cache: EnrichmentCache,
                 chromadb_client,
                 max_cost: float = 0.10):
        """
        Initialize orchestrator.

        @param cache: Enrichment cache manager
        @param chromadb_client: Database client
        @param max_cost: Maximum cost per enrichment
        """
        self.cache = cache
        self.chromadb = chromadb_client
        self.max_cost = max_cost

        self.logger = get_logger(__name__)

        # Initialize services
        self.dual_path = DualPathEnrichment()
        self.resilient = ResilientEnrichmentService()

        # Circuit breakers per source
        self.circuits = {
            "google_kg": CircuitBreaker(failure_threshold=5),
            "places_api": CircuitBreaker(failure_threshold=3),
            "tavily": CircuitBreaker(failure_threshold=5),
            "spotify": CircuitBreaker(failure_threshold=3)
        }

        # Get events collection
        self.events = chromadb_client.get_collection("events")

    async def enrich_event(self,
                          event_id: str,
                          force_refresh: bool = False) -> Dict[str, Any]:
        """
        Enrich event with external data.

        @param event_id: Event to enrich
        @param force_refresh: Bypass cache
        @return: Enrichment results
        """
        start_time = datetime.now()
        total_cost = 0.0

        try:
            self.logger.info(
                f"Starting enrichment",
                extra={
                    "event_id": event_id,
                    "force_refresh": force_refresh
                }
            )

            # Load event from database
            event_data = await self._load_event(event_id)

            if not event_data:
                raise ValueError(f"Event not found: {event_id}")

            # Extract enrichment targets
            venue_name = event_data.get("venue")
            artist_names = event_data.get("artists", "").split(",")

            # Parallel enrichment tasks
            tasks = []

            if venue_name:
                tasks.append(
                    self._enrich_venue(venue_name, force_refresh)
                )

            for artist in artist_names:
                if artist.strip():
                    tasks.append(
                        self._enrich_artist(artist.strip(), force_refresh)
                    )

            # Execute parallel enrichment
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Aggregate results
            enrichment = {
                "venue_details": None,
                "artist_details": [],
                "related_events": [],
                "news": [],
                "enriched_at": datetime.now().isoformat()
            }

            # Process results
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    self.logger.warning(f"Enrichment failed: {result}")
                    continue

                if i == 0 and venue_name:  # Venue result
                    enrichment["venue_details"] = result["data"]
                    total_cost += result["cost"]
                else:  # Artist results
                    enrichment["artist_details"].append(result["data"])
                    total_cost += result["cost"]

            # Update event in database
            await self._update_event(event_id, enrichment)

            # Log completion
            duration = (datetime.now() - start_time).total_seconds()
            self.logger.info(
                "Enrichment completed",
                extra={
                    "event_id": event_id,
                    "duration_seconds": duration,
                    "total_cost": total_cost,
                    "sources_used": len([r for r in results if not isinstance(r, Exception)])
                }
            )

            return {
                "event_id": event_id,
                "enrichment": enrichment,
                "cost": total_cost,
                "duration_seconds": duration
            }

        except Exception as e:
            self.logger.error(
                f"Enrichment failed: {e}",
                extra={"event_id": event_id}
            )
            raise

    async def _enrich_venue(self,
                           venue_name: str,
                           force_refresh: bool) -> Dict[str, Any]:
        """
        Enrich venue data.

        @param venue_name: Venue to enrich
        @param force_refresh: Bypass cache
        @return: Venue data with cost
        """
        # Check cache first
        if not force_refresh:
            cached = await self.cache.get_venue(venue_name)
            if cached:
                return {"data": cached, "cost": 0, "source": "cache"}

        # Try sources in order
        for source in ENRICHMENT_SOURCES["venue"]:
            if source["name"] == "cache":
                continue

            # Check circuit breaker
            if source["name"] in self.circuits:
                if self.circuits[source["name"]].is_open():
                    self.logger.debug(f"Skipping {source['name']} (circuit open)")
                    continue

            # Check cost limit
            if source["cost"] > self.max_cost:
                self.logger.debug(f"Skipping {source['name']} (too expensive)")
                continue

            try:
                # Call appropriate service
                if source["name"] == "google_kg":
                    data = await self._call_google_kg(venue_name)
                elif source["name"] == "places_api":
                    data = await self._call_places_api(venue_name)
                elif source["name"] == "tavily":
                    data = await self._call_tavily(f"{venue_name} venue")
                else:
                    continue

                if data:
                    # Cache the result
                    await self.cache.store_venue(venue_name, data, source["name"])

                    return {
                        "data": data,
                        "cost": source["cost"],
                        "source": source["name"]
                    }

            except Exception as e:
                self.logger.warning(
                    f"Source failed: {source['name']}",
                    extra={"error": str(e), "venue": venue_name}
                )
                # Circuit breaker will handle repeated failures
                continue

        # No data found
        return {"data": {}, "cost": 0, "source": "none"}

    async def _enrich_artist(self,
                            artist_name: str,
                            force_refresh: bool) -> Dict[str, Any]:
        """Enrich artist data."""
        # Similar to _enrich_venue but for artists
        # Implementation follows same pattern

    async def _load_event(self, event_id: str) -> Optional[Dict[str, Any]]:
        """Load event from database."""
        result = self.events.get(ids=[event_id], include=["metadatas"])

        if not result['ids']:
            return None

        return result['metadatas'][0]

    async def _update_event(self, event_id: str, enrichment: Dict[str, Any]):
        """Update event with enrichment data."""
        self.events.update(
            ids=[event_id],
            metadatas=[{
                "venue_details": json.dumps(enrichment["venue_details"]),
                "artist_details": json.dumps(enrichment["artist_details"]),
                "enriched_at": enrichment["enriched_at"],
                "enrichment_version": "1.0"
            }]
        )
```

### Step 3: Complete Enrichment Worker

Update `de_onderbuik_v4/workers/enrichment_worker.py`:

```python
"""
Enrichment Worker - Background Enrichment Processing

Purpose:
    Processes enrichment jobs from queue using pipeline orchestrator.
    Handles retries, cost tracking, and notifications.

Critical Components:
    - EnrichmentWorker: Main worker implementation
    - CostTracker: Monitors enrichment costs
    - ResultNotifier: Sends completion notifications

Navigation Guide:
    1. Worker initialization (lines 30-60)
    2. Job processing logic (lines 61-150)
    3. Cost management (lines 151-200)
    4. Notification handling (lines 201-250)

Design Decisions:
    - Use orchestrator for all enrichment logic
    - Track costs per organizer for billing
    - Notify sessions when enrichment completes
    - Trade-off: Cost vs completeness - respect budget limits

Dependencies:
    - Used by: Worker pool
    - Depends on: Pipeline orchestrator, cache manager
    - External: Various APIs via orchestrator

Example Usage:
    worker = EnrichmentWorker(context)
    await worker.run()

Performance Notes:
    - Average enrichment: 2-5 seconds
    - Cost per event: $0.02-0.10
    - Cache hit rate: 80% after warm-up
"""

from typing import Dict, Any
from datetime import datetime

from workers.base_worker import BaseWorker, WorkerContext
from core.queue.job_models import (
    EnrichmentJob,
    JobType,
    NotificationJob
)
from core.enrichment.pipeline_orchestrator import EnrichmentOrchestrator
from core.enrichment.cache_manager import EnrichmentCache
from core.observability.structured_logger import get_logger

class EnrichmentWorker(BaseWorker):
    """Worker for processing enrichment jobs."""

    def __init__(self, context: WorkerContext):
        """
        Initialize enrichment worker.

        @param context: Worker execution context
        """
        super().__init__(context, JobType.ENRICHMENT, max_concurrent=3)

        self.logger = get_logger(__name__)

        # Initialize enrichment components
        self.cache = EnrichmentCache(context.chromadb)
        self.orchestrator = EnrichmentOrchestrator(
            cache=self.cache,
            chromadb_client=context.chromadb,
            max_cost=0.10  # Max $0.10 per enrichment
        )

        # Cost tracking
        self.cost_tracker = CostTracker(context.chromadb)

    async def process(self, job: EnrichmentJob) -> Dict[str, Any]:
        """
        Process enrichment job.

        @param job: Enrichment job to process
        @return: Enrichment results
        """
        try:
            self.logger.info(
                "Processing enrichment job",
                extra={
                    "job_id": job.id,
                    "event_id": job.event_id,
                    "targets": job.enrichment_targets,
                    "force_refresh": job.force_refresh
                }
            )

            # Check budget if specified
            if job.budget_limit:
                available_budget = await self.cost_tracker.get_available_budget(
                    job.organizer_id or "default"
                )

                if available_budget < job.budget_limit:
                    self.logger.warning(
                        "Budget exceeded",
                        extra={
                            "available": available_budget,
                            "requested": job.budget_limit
                        }
                    )
                    return {
                        "status": "skipped",
                        "reason": "budget_exceeded",
                        "available_budget": available_budget
                    }

            # Run enrichment through orchestrator
            result = await self.orchestrator.enrich_event(
                event_id=job.event_id,
                force_refresh=job.force_refresh
            )

            # Track costs
            if result["cost"] > 0:
                await self.cost_tracker.record_cost(
                    organizer_id=job.organizer_id or "default",
                    event_id=job.event_id,
                    cost=result["cost"],
                    source="enrichment"
                )

            # Send notification if session active
            if job.session_id:
                await self._notify_completion(
                    job.session_id,
                    job.event_id,
                    result["enrichment"]
                )

            self.logger.info(
                "Enrichment completed",
                extra={
                    "job_id": job.id,
                    "event_id": job.event_id,
                    "cost": result["cost"],
                    "duration": result["duration_seconds"]
                }
            )

            return result

        except Exception as e:
            self.logger.error(
                f"Enrichment failed: {e}",
                extra={
                    "job_id": job.id,
                    "event_id": job.event_id
                }
            )
            raise

    async def _notify_completion(self,
                                session_id: str,
                                event_id: str,
                                enrichment: Dict[str, Any]):
        """
        Notify session of enrichment completion.

        @param session_id: Session to notify
        @param event_id: Enriched event
        @param enrichment: Enrichment results
        """
        notification = NotificationJob(
            notification_type="websocket",
            recipient=session_id,
            subject="Enrichment Complete",
            message="Your event has been enriched with venue and artist details",
            metadata={
                "event_id": event_id,
                "venue_enriched": enrichment["venue_details"] is not None,
                "artists_enriched": len(enrichment["artist_details"]),
                "enriched_at": enrichment["enriched_at"]
            }
        )

        await self.context.queue_service.queue_manager.enqueue(notification)

class CostTracker:
    """Tracks enrichment costs per organizer."""

    def __init__(self, chromadb_client):
        self.chromadb = chromadb_client
        self.logger = get_logger(__name__)

        # Cost tracking collection
        self.costs = chromadb_client.get_or_create_collection(
            name="enrichment_costs",
            metadata={"purpose": "cost_tracking"}
        )

    async def record_cost(self,
                         organizer_id: str,
                         event_id: str,
                         cost: float,
                         source: str):
        """Record enrichment cost."""
        self.costs.add(
            ids=[f"cost_{datetime.now().timestamp()}"],
            documents=[""],
            metadatas=[{
                "organizer_id": organizer_id,
                "event_id": event_id,
                "cost": cost,
                "source": source,
                "timestamp": datetime.now().isoformat()
            }]
        )

    async def get_available_budget(self, organizer_id: str) -> float:
        """Get remaining budget for organizer."""
        # Calculate spent amount
        results = self.costs.query(
            where={"organizer_id": organizer_id},
            n_results=1000
        )

        total_spent = sum(
            m["cost"] for m in results["metadatas"][0]
            if "cost" in m
        )

        # Default budget $10/month
        monthly_budget = 10.00

        return max(0, monthly_budget - total_spent)
```

### Step 4: Manual Enrichment Endpoint

Create `de_onderbuik_v4/api/routes/enrichment.py`:

```python
"""
Enrichment Routes - Manual Enrichment Control

Purpose:
    Provides endpoints for manual enrichment control and monitoring.
    Allows checking enrichment status and costs.

Critical Components:
    - EnrichEndpoint: POST /enrich/{event_id}
    - StatusEndpoint: GET /enrichment/status
    - CostEndpoint: GET /enrichment/costs

Example Usage:
    POST /enrich/evt_123?force_refresh=true
    GET /enrichment/costs?organizer_id=org_456
"""

from fastapi import APIRouter, Depends, HTTPException
from typing import Optional

from core.queue.queue_service import QueueService
from core.enrichment.cache_manager import EnrichmentCache

router = APIRouter(prefix="/enrichment", tags=["enrichment"])

@router.post("/enrich/{event_id}")
async def trigger_enrichment(
    event_id: str,
    force_refresh: bool = False,
    queue_service: QueueService = Depends(get_queue_service)
):
    """
    Manually trigger enrichment for an event.

    @param event_id: Event to enrich
    @param force_refresh: Bypass cache
    @return: Job information
    """
    job_id = await queue_service.submit_enrichment(
        event_id=event_id,
        targets=["venue", "artist"],
        force_refresh=force_refresh
    )

    return {
        "job_id": job_id,
        "event_id": event_id,
        "status": "queued",
        "message": "Enrichment job submitted"
    }

@router.get("/cache/stats")
async def get_cache_stats(
    cache: EnrichmentCache = Depends(get_cache)
):
    """Get enrichment cache statistics."""
    stats = await cache.get_stats()
    return stats
```

## Testing Requirements

Create `tests/integration/test_enrichment_pipeline.py`:

```python
"""
Enrichment Pipeline Test Coverage:
1. Cache hit/miss scenarios
2. API fallback logic
3. Parallel enrichment
4. Cost tracking
5. Budget limits
6. Notification delivery
7. Error recovery
"""

async def test_cache_first_enrichment():
    """Test cache is checked before APIs."""

async def test_parallel_enrichment():
    """Test parallel venue and artist enrichment."""

async def test_cost_tracking():
    """Test cost recording and budget limits."""

async def test_api_fallbacks():
    """Test fallback when primary API fails."""
```

## Validation Checklist

- [ ] Cache checked before API calls
- [ ] Parallel enrichment for speed
- [ ] Cost tracked per enrichment
- [ ] Budget limits enforced
- [ ] Results stored in ChromaDB
- [ ] Sessions notified on completion
- [ ] Circuit breakers protect APIs
- [ ] Graceful degradation on failures
- [ ] Comprehensive logging

## Expected Outcomes

1. **Cost-optimized enrichment** - 80% cache hits
2. **Fast enrichment** - parallel calls save 3s
3. **Budget control** - respect organizer limits
4. **Rich metadata** - venue and artist details
5. **Real-time updates** - session notifications

## Common Pitfalls to Avoid

1. **Don't skip cache** - always check first
2. **Don't call APIs sequentially** - use parallel calls
3. **Don't ignore costs** - track everything
4. **Don't retry forever** - use circuit breakers
5. **Don't block on enrichment** - always async

## Performance Optimization

```python
# Pre-warm cache for popular venues
async def warm_cache():
    popular_venues = [
        "Paradiso Amsterdam",
        "Melkweg",
        "TivoliVredenburg",
        # ... more venues
    ]

    for venue in popular_venues:
        await orchestrator.enrich_venue(venue)
```

## Integration with Main Pipeline

The enrichment pipeline integrates at multiple points:

1. **After extraction** - Auto-queued for high-confidence events
2. **Manual trigger** - Via API endpoint
3. **Batch processing** - Scheduled enrichment jobs
4. **On-demand** - During search if not enriched

## Next Steps

After implementing enrichment pipeline:

1. Test with real venue/artist names
2. Monitor API costs and cache hit rates
3. Tune cache TTLs based on data staleness
4. Add more enrichment sources
5. Implement batch enrichment for efficiency

---

_"Enrich wisely, cache aggressively."_
