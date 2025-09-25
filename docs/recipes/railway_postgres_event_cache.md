# Recipe 014: Railway Postgres Event Cache

**Objective**: Integrate Railway Postgres as the canonical store for poster-derived entities, venues, and events, enabling cache-aware enrichment, chatbot queries, and website rendering without redundant external calls.

## Context

Poster analyses (see `de_onderbuik/scrapers/extract.py`) currently produce rich JSON outputs but lack a persistent cache. This recipe shows how to persist normalized entities, venues, and events; detect duplicates using deterministic hashes; and expose reusable query helpers for the chatbot questions. It builds on the functional pipeline orchestrators in `de_onderbuik/enrichment/orchestrator.py` and the extraction flows already in place. No prior database layer exists, so we introduce one alongside tests, logging, and documentation updates.

This recipe provides:

- Railway Postgres schema tailored for ingestion cache and querying
- Functional repository helpers for ingestion, cache reuse, and chatbot queries
- Deterministic hashing strategy for dedupe and TTL-based enrichment reuse
- Structured logging plus testing guidance to keep coverage high
- Documentation updates to keep product artifacts aligned

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                Railway Postgres (Authoritative Store)        │
│   - tables: entities, venues, events, ingestion_runs, cache   │
└───────────────┬───────────────────────────────┬───────────────┘
                │                               │
        ┌───────▼────────┐              ┌───────▼────────┐
        │ Repository FN   │              │ Query Helpers   │
        │ (pure functions │              │ (chatbot, site) │
        │  wrapping SQL)  │              │                 │
        └───────┬─────────┘              └────────┬────────┘
                │                                   │
┌───────────────▼──────────────────────────┐   ┌────▼──────────────────┐
│ Extraction & Enrichment Orchestrators    │   │ CLI / Agent / Website │
│ - `Extractor.extract_and_enrich`         │   │ - Chatbot answers      │
│ - `ParallelizedTextEnrichmentOrchestrator`│  │ - Web listings         │
└──────────────────────────────────────────┘   └───────────────────────┘
```

## Implementation Steps

### Step 1: Define Postgres Schema (Railway)

Provision Railway Postgres and capture the `DATABASE_URL` in environment configuration (documented via `.env.example`, never mutate `.env`). Create migrations defining the schema:

```sql
CREATE TABLE entities (
    entity_id UUID PRIMARY KEY,
    entity_type TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    city_slug TEXT NOT NULL,
    enriched_at TIMESTAMPTZ NOT NULL,
    enrichment_version TEXT NOT NULL,
    social_handles JSONB NOT NULL,
    enriched_payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE venues (
    venue_id UUID PRIMARY KEY,
    entity_id UUID NOT NULL REFERENCES entities(entity_id),
    street_address TEXT,
    geo JSONB,
    city_slug TEXT NOT NULL,
    enrichment_state TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE events (
    event_id UUID PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    start_datetime TIMESTAMPTZ NOT NULL,
    end_datetime TIMESTAMPTZ NOT NULL,
    city_slug TEXT NOT NULL,
    venue_id UUID REFERENCES venues(venue_id),
    entity_ids UUID[] NOT NULL,
    pricing JSONB NOT NULL,
    source_poster_signature TEXT NOT NULL,
    last_verified_at TIMESTAMPTZ NOT NULL,
    publication_status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ingestion_runs (
    poster_signature TEXT PRIMARY KEY,
    ingested_at TIMESTAMPTZ NOT NULL,
    vision_confidence NUMERIC(5,4),
    cached_entities UUID[],
    cached_events UUID[],
    status TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE enrichment_cache (
    cache_key TEXT PRIMARY KEY,
    response JSONB NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    ttl_expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_events_city_start
    ON events (city_slug, start_datetime);

CREATE INDEX idx_events_city_end
    ON events (city_slug, end_datetime);

CREATE UNIQUE INDEX idx_entities_signature
    ON entities (normalized_name, entity_type);
```

### Step 2: Deterministic Hashing Utilities

Design a functional utility module (e.g., `de_onderbuik/utils/signatures.py`) for stable hashing:

```python
"""
Signature Utilities - Deterministic hashing for poster artifacts.

Purpose:
    Generate repeatable signatures to detect duplicates before enrichment.

Critical Components:
    - poster_signature_from_payload: stable hash for raw poster JSON
    - entity_signature: deterministic UUID for entity rows
    - event_signature: deterministic UUID for event rows
    - venue_signature: deterministic UUID for venue rows
"""

from hashlib import sha256
from typing import Mapping
from uuid import UUID, uuid5, NAMESPACE_URL
import json

def poster_signature_from_payload(payload: Mapping[str, object]) -> str:
    """Compute deterministic poster signature."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return sha256(serialized.encode("utf-8")).hexdigest()

def entity_signature(name: str, entity_type: str, city_slug: str) -> UUID:
    """Generate deterministic UUID for an entity."""
    seed = f"{entity_type.lower()}::{name.lower().strip()}::{city_slug.lower()}"
    return uuid5(NAMESPACE_URL, seed)

# Mirror pattern for venue_signature and event_signature using canonical seeds.
```

### Step 3: Postgres Repository Functions

Introduce an async repository layer (conceptually `de_onderbuik/core/repository/postgres_repository.py`) using pure functions:

```python
"""
Postgres Repository - Functional data access helpers.

Purpose:
    Provide explicit SQL operations for entities, venues, events, and caches.
"""

from datetime import datetime
from typing import Mapping, Sequence
import logging
import asyncpg

logger = logging.getLogger(__name__)

async def fetch_events_within_window(
    pool: asyncpg.Pool,
    city_slug: str,
    window_start: datetime,
    window_end: datetime
) -> Sequence[Mapping[str, object]]:
    """Fetch publish-ready events in the interval."""
    if window_start >= window_end:
        raise ValueError("window_start must precede window_end")

    query = """
        SELECT event_id, title, description, start_datetime, end_datetime,
               city_slug, venue_id, entity_ids, pricing, publication_status
        FROM events
        WHERE city_slug = $1
          AND start_datetime >= $2
          AND start_datetime < $3
          AND publication_status = 'ready'
        ORDER BY start_datetime ASC;
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(query, city_slug, window_start, window_end)
        logger.info(
            "events_window_query_completed",
            extra={
                "city_slug": city_slug,
                "result_count": len(rows),
                "window_start": window_start.isoformat(),
                "window_end": window_end.isoformat()
            }
        )
        return rows

# Implement additional helpers:
# - upsert_entity_record
# - upsert_venue_record
# - upsert_event_record
# - record_ingestion_run
# - fetch/put_enrichment_cache
```

### Step 4: Ingestion Flow Integration

Wire the extraction pipeline to the repository helpers (example placeholder):

```python
async def ingest_poster_payload(
    payload: Mapping[str, object],
    pool: asyncpg.Pool,
    enrichment_client: EnrichmentClient
) -> None:
    """Ingest poster payload with cache-aware logic."""
    poster_sig = poster_signature_from_payload(payload)
    run_state = await fetch_ingestion_run(pool, poster_sig)
    if run_state and run_state["status"] == "complete":
        logger.info("poster_already_processed", extra={"poster_signature": poster_sig})
        return

    # Normalize entities, venues, and events.
    # Check cache TTL, trigger enrichment if stale, then upsert records.
    # Log every decision (cache_hit/cache_miss, enrichment_started, etc.).
    # Record ingestion_runs entry upon success/failure.
```

### Step 5: Chatbot Query Helpers

Define helpers for the two chatbot questions (e.g., `de_onderbuik/services/chatbot_queries.py`):

```python
from datetime import datetime, timedelta
from typing import Mapping, Sequence

async def build_tonight_response(pool, city_slug: str, now: datetime) -> Sequence[Mapping[str, object]]:
    """Return events happening tonight in the given city."""
    end_of_day = datetime(
        year=now.year,
        month=now.month,
        day=now.day,
        tzinfo=now.tzinfo
    ) + timedelta(days=1)
    events = await fetch_events_within_window(pool, city_slug, now, end_of_day)
    return [
        {
            "event_id": row["event_id"],
            "title": row["title"],
            "start_time": row["start_datetime"],
            "end_time": row["end_datetime"],
            "venue_id": row["venue_id"],
            "pricing": row["pricing"]
        }
        for row in events
    ]

async def build_week_response(pool, city_slug: str, now: datetime) -> Sequence[Mapping[str, object]]:
    """Return events for the current calendar week."""
    end_of_week = (now + timedelta(days=6 - now.weekday())).replace(
        hour=23, minute=59, second=59, microsecond=0
    )
    events = await fetch_events_within_window(pool, city_slug, now, end_of_week)
    return [
        {
            "event_id": row["event_id"],
            "title": row["title"],
            "start_time": row["start_datetime"],
            "end_time": row["end_datetime"],
            "venue_id": row["venue_id"],
            "pricing": row["pricing"]
        }
        for row in events
    ]
```

### Step 6: Logging & Observability

- Use structured logging with keys: `operation`, `poster_signature`, `entity_id`, `cache_state`, `latency_ms`.
- Emit INFO logs for cache decisions, WARNING for stale TTLs, ERROR for failed upserts.
- Plan metrics: cache hit rate, query latency, enrichment count per poster.

### Step 7: Testing Strategy

- **Unit tests**: hashing utilities, repository functions (mock asyncpg), chatbot helpers.
- **Integration tests**: use Railway Postgres or local Docker to verify ingestion flows, ensuring enrichment client is mocked to count invocations.
- **Performance tests**: validate query latency under concurrent load and ingestion throughput across multiple posters.

### Step 8: Documentation Updates

Upon implementation:

- Update `docs/product_overview.md` to describe the Railway Postgres cache integration.
- Update `NAVIGATION_GUIDE.md` with entry points to repository and chatbot helpers.
- Extend `.env.example` with database configuration values (see Configuration section).
- Add logging expectations to centralized logging doc (if present).

## Configuration Requirements

Document the following additions in `.env.example` (do not modify `.env`):

```bash
# Railway Postgres connection
DATABASE_URL=postgresql+asyncpg://user:password@hostname:5432/dbname  # Main database
DB_POOL_MIN=1  # Minimum pooled connections (align with deployment tier)
DB_POOL_MAX=10  # Maximum pooled connections
DB_STATEMENT_TIMEOUT_MS=10000  # Statement timeout to prevent runaway queries
DB_ENRICHMENT_TTL_HOURS=168  # TTL for enrichment reuse (e.g., 7 days)
```

## Testing Requirements

Plan test files:

- `tests/unit/test_signatures.py`

  - `test_poster_signature_stable`
  - `test_entity_signature_case_insensitive`
  - `test_event_signature_changes_when_schedule_differs`

- `tests/unit/test_postgres_repository.py`

  - `test_fetch_events_within_window_sorted`
  - `test_upsert_entity_record_updates_timestamp`
  - `test_record_ingestion_run_persists_state`

- `tests/integration/test_ingestion_cache_flow.py`

  - `test_first_ingestion_triggers_enrichment`
  - `test_second_ingestion_skips_enrichment_within_ttl`

- `tests/integration/test_chatbot_queries.py`

  - `test_tonight_query_filters_by_city`
  - `test_week_query_runs_with_expected_window`

- `tests/performance/test_event_queries.py`
  - `test_concurrent_tonight_queries_under_latency_budget`

## Monitoring & Logging Strategy

Ensure structured logs match existing Rich logging format in `de_onderbuik/utils/rich_utils.py`. Proposed log schema:

```python
logger.info(
    "entity_cache_decision",
    extra={
        "entity_id": str(entity_id),
        "poster_signature": poster_sig,
        "cache_state": cache_state,
        "enrichment_ttl_hours": ttl_hours
    }
)
```

Alerting thresholds (for future observability tooling):

- Cache hit rate < 0.7 → warning
- Query latency p95 > 300 ms → warning
- Enrichment errors > 0 within an hour → critical

## Success Criteria

- Poster ingestion persists normalized entities, venues, and events with deterministic dedupe.
- Pipeline reuses cached enrichments when TTL valid, reducing redundant external calls.
- Chatbot helpers return ready-to-render payloads for “tonight” and “this week”.
- Tests cover hashing, repositories, ingestion cache flows, and chatbot queries with >90% coverage for new modules.
- Documentation and configuration templates updated to reflect database usage.

---

**Recipe Metadata:**

- **Complexity**: Medium
- **Estimated Implementation Time**: 2-3 days of focused work
- **Dependencies**: None
- **Impact**: Enables Railway-native caching, chatbot support, and website population
- **Priority**: P0

---

_Template Version: 1.0_
_Last Updated: 2025-09-25_
_Next Review: After first implementation_
