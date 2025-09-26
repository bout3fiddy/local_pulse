# Recipe 014: Local Postgres Event Cache

**Objective**: Integrate local Postgres as the canonical store for poster-derived entities, venues, and events, enabling cache-aware enrichment, chatbot queries, and website rendering without redundant external calls.

## Context

Poster analyses (see `de_onderbuik/scrapers/extract.py`) currently produce rich JSON outputs but lack a persistent cache. This recipe shows how to persist normalized entities, venues, and events; detect duplicates using deterministic hashes; and expose reusable query helpers for the chatbot questions. It builds on the functional pipeline orchestrators in `de_onderbuik/enrichment/orchestrator.py` and the extraction flows already in place. No prior database layer exists, so we introduce one alongside tests, logging, and documentation updates.

This recipe provides:

- Local Postgres schema tailored for ingestion cache and querying
- Functional repository helpers for ingestion, cache reuse, and chatbot queries
- Deterministic hashing strategy for dedupe and TTL-based enrichment reuse
- Structured logging plus testing guidance to keep coverage high
- Documentation updates to keep product artifacts aligned

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                Local Postgres (Authoritative Store)          │
│   - tables: posters, entities, venues, events, cache         │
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
│ - `extract.py` pipeline                  │   │ - Chatbot answers      │
│ - Entity enrichment flows                │   │ - Web listings         │
└──────────────────────────────────────────┘   └───────────────────────┘
```

## Implementation Steps

### Step 1: Define Postgres Schema (Local)

Set up local Postgres and capture the `DATABASE_URL` in environment configuration (documented via `.env.example`, never mutate `.env`). Create migrations defining the schema based on current JSON output structure:

```sql
-- Primary poster table - stores raw extraction results
CREATE TABLE posters (
    poster_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    text_hash TEXT UNIQUE NOT NULL, -- The hash from cpu_ocr.text_hash for deduplication
    file_path TEXT,
    processing_date TIMESTAMPTZ NOT NULL,
    total_processing_time INTERVAL,
    vision_model TEXT NOT NULL,
    enrichment_providers TEXT[] NOT NULL,

    -- OCR data
    extracted_text TEXT,
    word_count INTEGER,
    ocr_confidence NUMERIC(8,4),
    ocr_processing_time INTERVAL,
    ocr_strategy TEXT,

    -- Vision analysis
    overall_theme TEXT,
    visual_style TEXT,
    target_audience TEXT,
    atmosphere TEXT,
    notable_clues TEXT[],

    -- Clean extracted poster text
    poster_text TEXT,

    -- Website info (if available)
    website_url TEXT,
    website_source TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Entities table - normalized from JSON entities array
CREATE TABLE entities (
    entity_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL, -- Artist, Venue, Artist Collective, etc.
    confidence NUMERIC(3,2) NOT NULL, -- 0.00 to 1.00
    insights TEXT,
    is_musical BOOLEAN NOT NULL DEFAULT FALSE,
    description TEXT,
    search_query TEXT,

    -- Social media (JSONB for flexibility)
    social_media JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Events table - normalized from JSON events array
CREATE TABLE events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    schedule TEXT[], -- Array of schedule strings like "28 SEPTEMBER 11:00 - 17:00"
    location TEXT,
    performers TEXT[], -- Array of performer names
    pricing JSONB, -- Store pricing info as JSON (can be empty array)

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Enrichment cache for external API calls
CREATE TABLE enrichment_cache (
    cache_key TEXT PRIMARY KEY,
    response JSONB NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ttl_expires_at TIMESTAMPTZ NOT NULL
);

-- Indexes for performance
CREATE INDEX idx_posters_text_hash ON posters (text_hash);
CREATE INDEX idx_posters_processing_date ON posters (processing_date);
CREATE INDEX idx_entities_poster_id ON entities (poster_id);
CREATE INDEX idx_entities_name_type ON entities (name, entity_type);
CREATE INDEX idx_events_poster_id ON events (poster_id);
CREATE INDEX idx_events_title ON events (title);
CREATE INDEX idx_enrichment_cache_ttl ON enrichment_cache (ttl_expires_at);
```

### Step 2: Key Schema Design Decisions

The schema is designed around the actual JSON output structure from our extraction pipeline:

**Primary Key Strategy:**

- `posters.text_hash` serves as the natural deduplication key (from `cpu_ocr.text_hash`)
- All tables use UUID primary keys with proper foreign key relationships
- `poster_id` connects entities and events back to their source poster

**Deduplication Logic:**

- Before processing a new image, check if `text_hash` already exists in `posters` table
- If exists, skip processing and return cached results
- If not exists, process image and store all results with relationships intact

**Data Mapping from JSON:**

- `metadata` section → `posters` table fields (processing_date, vision_model, etc.)
- `cpu_ocr` section → `posters` OCR-related fields
- `vision_analysis` section → `posters` analysis fields
- `entities` array → `entities` table (one row per entity)
- `events` array → `events` table (one row per event)
- `website` object → `posters.website_url` and `website_source`

## Configuration Requirements

Document the following additions in `.env.example` (do not modify `.env`):

```bash
# Local Postgres connection
DATABASE_URL=postgresql://user:password@localhost:5432/local_pulse  # Local database
DB_POOL_MIN=1  # Minimum pooled connections
DB_POOL_MAX=10  # Maximum pooled connections
DB_STATEMENT_TIMEOUT_MS=10000  # Statement timeout to prevent runaway queries
DB_ENRICHMENT_TTL_HOURS=168  # TTL for enrichment reuse (e.g., 7 days)
```

## Example Usage

**Deduplication Flow:**

1. Extract `text_hash` from new image processing
2. Query: `SELECT poster_id FROM posters WHERE text_hash = $1`
3. If found: Return existing data from `entities` and `events` tables
4. If not found: Process image, insert into all tables with proper relationships

**Data Relationships:**

- One poster can have multiple entities (artists, venues)
- One poster can have multiple events
- All entities and events link back to their source poster
- Cache table is independent for API call optimization

---

**Recipe Metadata:**

- **Complexity**: Medium
- **Estimated Implementation Time**: 1-2 days of focused work
- **Dependencies**: Local Postgres setup
- **Impact**: Enables local database caching, deduplication, and structured data storage
- **Priority**: P0

---

_Template Version: 1.0_
_Last Updated: 2025-09-26_
_Next Review: After first implementation_
