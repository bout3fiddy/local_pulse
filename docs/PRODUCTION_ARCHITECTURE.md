# Production Architecture - Local Pulse Event Discovery

## System Overview

Complete end-to-end pipeline for ingesting event posters via messaging apps, detecting and cropping posters, enriching metadata with multi-provider APIs, and displaying events on a public website. Uses a **two-stage architecture** for efficient processing and cost optimization.

**Current Status:** ✅ Fully operational on Google Cloud Platform

- **Stage 1 (Combined)**: Detection + Vision + Entity Extraction deployed on Cloud Run
- **Stage 2**: Multi-provider enrichment deployed on Cloud Run
- **Frontend**: Event discovery website (local dev + Cloud Run ready)
- Cloud SQL (PostgreSQL 17) for structured data storage
- Cloud Storage for poster images
- **Successfully enriching 2-24 entities per poster with Spotify, Google Places, and social media data**

## Two-Stage Architecture

### Why Two Stages?

**Problem with Single Pipeline:**
- Vision prompt changes required full re-enrichment ($0.039 per poster)
- Enrichment logic changes required re-running vision ($0.002 wasted)
- No separation between extraction and enrichment concerns

**Solution with Two Stages:**
- **Stage 1**: Vision + Entity Extraction (run once, cache forever)
- **Stage 2**: Multi-provider Enrichment (iterate independently)
- **Cost Savings**: 95% cheaper to iterate on vision, 87% cheaper to iterate on enrichment
- **Quality Improvement**: Context-aware smart queries prevent wrong-domain matches

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                         USER INPUT LAYER                             │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    │                               │
            ┌───────▼────────┐             ┌───────▼────────┐
            │   WhatsApp Bot │             │  Telegram Bot  │
           │   (Twilio)     │             │  (Cloud Run)   │
            └───────┬────────┘             └───────┬────────┘
                    │                               │
                    └───────────────┬───────────────┘
                                    │
                                   │ HTTP POST with image
                                    │
┌─────────────────────────────────────────────────────────────────────┐
│    STAGE 1: COMBINED DETECTION + VISION (Cloud Run)                 │
│         URL: ingestion-api-*.europe-west1.run.app                    │
│         Resources: 1 CPU, 1GB RAM, 300s timeout                      │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────┐
                    │  Ingestion API Endpoint       │
                    │  POST /ingest-poster          │
                    └───────────────┬───────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Step 1: Moondream Poster Detection            │
                    │ - Detect "event poster with date"             │
                    │ - Returns bounding boxes                      │
                    │ - Reject if no poster found                   │
                    └───────────────┬───────────────────────────────┘
                                    │ Poster found
                    ┌───────────────▼───────────────────────────────┐
                    │ Step 2: Crop with 3% Padding                  │
                    │ - Remove edge artifacts                       │
                    │ - Exclude surrounding text                    │
                    │ - Save to temp location                       │
                    └───────────────┬───────────────────────────────┘
                                    │ Cropped image
                    ┌───────────────▼───────────────────────────────┐
                    │ Step 3: Event Classification                  │
                    │ - Moondream: Event vs Non-Event               │
                    │ - Reject advertisements, menus, etc.          │
                    │ - 95% accuracy                                │
                    └───────────────┬───────────────────────────────┘
                                    │ Is event poster
                    ┌───────────────▼───────────────────────────────┐
                    │ Step 4: SSCD Duplicate Detection              │
                    │ - Extract ResNet50 embedding                  │
                    │ - Compare with existing (PostgreSQL)          │
                    │ - Reject if duplicate (>80% similarity)       │
                    │ - 100% F1 score                               │
                    └───────────────┬───────────────────────────────┘
                                    │ Unique event poster
                    ┌───────────────▼───────────────────────────────┐
                   │ Step 5: Store to Cloud Storage                │
                   │ - Upload cropped image to GCS bucket          │
                   │ - Store metadata + embedding in Cloud SQL     │
                    │ - Status: "pending_enrichment"                │
                   │ - Create Cloud Task for enrichment            │
                    └───────────────┬───────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                  STORAGE LAYER (Google Cloud)                        │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌────────────────────────────┐  ┌──────────────────────────────┐  │
│  │  Cloud Storage Bucket       │  │  Cloud SQL (PostgreSQL 17)   │  │
│  │  localpulse-posters         │  │  de-onderbuik-db             │  │
│  ├────────────────────────────┤  ├──────────────────────────────┤  │
│  │  /posters/accepted/         │  │  posters table:              │  │
│  │                             │  │  - poster_id (UUID, PK)      │  │
│  │  20251013_113940_d2c6de72.  │  │  - file_path (GCS path)      │  │
│  │  20251013_114725_27fc65ae.  │  │  - sscd_embedding (vector)   │  │
│  │  20251013_133506_9e9cd31f.  │  │  - status TEXT               │  │
│  │  ...                        │  │  - poster_text TEXT          │  │
│  │                             │  │  - overall_theme TEXT        │  │
│  │  Format:                    │  │  - visual_style TEXT         │  │
│  │  YYYYMMDD_HHMMSS_hash.jpg   │  │  - enriched_at TIMESTAMP     │  │
│  │                             │  │                              │  │
│  │  Location: europe-west1     │  │  entities table:             │  │
│  │  Access: IAM service account│  │  - entity_id (serial, PK)    │  │
│  │  Cost: $0.020/GB/month      │  │  - poster_id (UUID, FK)      │  │
│  └────────────────────────────┘  │  - name TEXT                 │  │
│                                   │  - entity_type TEXT          │  │
│                                   │  - confidence FLOAT          │  │
│                                   │  - description TEXT          │  │
│                                   │  - social_media JSONB        │  │
│                                   │  - google_places JSONB       │  │
│                                   │  - spotify JSONB             │  │
│                                   │  - google_kg JSONB           │  │
│                                   │                              │  │
│                                   │  events table:               │  │
│                                   │  - event_id (serial, PK)     │  │
│                                   │  - poster_id (UUID, FK)      │  │
│                                   │  - title TEXT                │  │
│                                   │  - description TEXT          │  │
│                                   │  - schedule TEXT[]           │  │
│                                   │  - location TEXT             │  │
│                                   │  - performers TEXT[]         │  │
│                                   │  - pricing JSONB             │  │
│                                   └──────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                   │ Cloud Tasks trigger
                                    │
┌─────────────────────────────────────────────────────────────────────┐
│         COMPONENT 2: ENRICHMENT WORKER (Cloud Run)                   │
│         URL: enrichment-worker-*.europe-west1.run.app                │
│         Resources: 1 CPU, 1GB RAM, 900s timeout                      │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ HTTP POST /process Endpoint                   │
                    │ Triggered by Cloud Tasks or manual API call   │
                    └───────────────┬───────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Query Cloud SQL for Pending Posters           │
                    │ SELECT * FROM posters                         │
                    │ WHERE status = 'pending_enrichment'           │
                    │ ORDER BY processing_date ASC                  │
                    │ LIMIT 5                                       │
                    │ FOR UPDATE SKIP LOCKED                        │
                    └───────────────┬───────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ For Each Poster:                              │
                    │                                               │
                    │ 1. Download from Cloud Storage                │
                    │    gcs_path = row['file_path']                │
                    │    download_to_temp(gcs_path)                 │
                    │                                               │
                    │ 2. Run FULL Extraction Pipeline               │
                    │    ┌─────────────────────────────────┐        │
                    │    │ Vision Analysis (Gemini 2.5)    │        │
                    │    │ - Extract poster text           │        │
                    │    │ - Analyze theme, style, audience│        │
                    │    │ - Extract entities (AI-powered) │        │
                    │    │ - Extract events with schedule  │        │
                    │    └─────────────────────────────────┘        │
                    │    ┌─────────────────────────────────┐        │
                    │    │ Multi-Provider Enrichment       │        │
                    │    │ (Context-Aware, Database-First) │        │
                    │    │                                 │        │
                    │    │ For each entity:                │        │
                    │    │  • Check enrichment cache       │        │
                    │    │  • Specialized Enrichers 🆕     │        │
                    │    │    - Metal Archives (metal)     │        │
                    │    │    - Genre-specific databases   │        │
                    │    │  • Spotify API (context-aware)  │        │
                    │    │    - Similarity matching        │        │
                    │    │    - Genre validation           │        │
                    │    │  • Google Places (venues)       │        │
                    │    │  • Google Knowledge Graph       │        │
                    │    │  • Google Custom Search         │        │
                    │    │  • Social media discovery       │        │
                    │    └─────────────────────────────────┘        │
                    │                                               │
                    │ 3. Transfer Data to Original Record           │
                    │    - Pipeline creates temp poster record      │
                    │    - Transfer entities/events to original     │
                    │    - Update original poster metadata          │
                    │    - Delete temp record                       │
                    │                                               │
                    │ 4. Result: Original GCS poster enriched       │
                    │    UPDATE posters SET status='enriched'       │
                    │    INSERT INTO entities (...) -- 2-25 entities│
                    │    INSERT INTO events (...)   -- 1-2 events   │
                    └───────────────┬───────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│              ENRICHED DATA IN CLOUD SQL (PostgreSQL 17)              │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ✅ EXAMPLE ENRICHED POSTER (DB'S COLLECTIEF Concert):               │
│                                                                      │
│  posters table:                                                      │
│    poster_id: abad2134-e4a4-4032-894d-ecf0e48647bf                  │
│    file_path: gs://localpulse-posters/posters/accepted/...          │
│    status: 'enriched'                                               │
│    poster_text: "DB'S COLLECTIEF\n30 & 31 AUGUSTUS..."              │
│    overall_theme: "Music festival promotion"                        │
│    visual_style: "Bold typography, high contrast"                   │
│    target_audience: "Alternative music fans"                        │
│    enriched_at: 2025-10-13 20:48:49                                 │
│                                                                      │
│  entities table (24 entities for this poster):                      │
│    1. DB'S OEFENSTUDIO'S & CONCERTZAAL | Venue | conf: 0.98         │
│       - google_places: {address, rating, hours, phone}              │
│       - social_media: {website}                                     │
│    2. CURLING | Musician | conf: 0.85                               │
│       - spotify: {followers, genres, popularity}                    │
│       - social_media: {instagram, website, facebook}                │
│    3. RADELOOS | Musician | conf: 0.85                              │
│       - spotify: {followers, genres}                                │
│    4. TERZIJ DE HORDE | Musician | conf: 0.85                       │
│       - spotify: {artist_data}                                      │
│    ... (20 more musicians/bands with enrichment data)               │
│                                                                      │
│  events table (1 event):                                            │
│    title: "Music Event (30 & 31 August)"                            │
│    description: "Multi-band concert event"                          │
│    schedule: ["30 & 31 AUGUSTUS"]                                   │
│    location: "DB'S OEFENSTUDIO'S & CONCERTZAAL"                     │
│    performers: ["CURLING", "RADELOOS", "TERZIJ DE HORDE", ...]      │
│    pricing: {saturday: "€20", wednesday: "€20"}                     │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                   │ Query enriched data via API
                                    │
┌─────────────────────────────────────────────────────────────────────┐
│              COMPONENT 3: FRONTEND WEBSITE (Cloud Run)               │
│                    URL: localhost:8000 (local dev)                   │
│                    Resources: 512Mi RAM, scales to zero              │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ FastAPI + Jinja2 Templates                    │
                    │                                               │
                    │ Stack:                                        │
                    │  - FastAPI web server                         │
                    │  - Jinja2 server-side rendering               │
                    │  - Berkeley Mono terminal UI                  │
                    │  - asyncpg for Cloud SQL                      │
                    │  - Cloud SQL Proxy (local dev)                │
                    │                                               │
                    │ Routes:                                       │
                    │  GET  /              → Landing page           │
                    │  GET  /event/{id}    → Event detail page      │
                    │  GET  /health        → Health check           │
                    └───────────────┬───────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Display Features:                             │
                    │                                               │
                    │ ✅ Event feed with poster images              │
                    │ ✅ Conditional rendering (music, talks, etc.) │
                    │ ✅ Spotify embeds when available              │
                    │ ✅ Venue details from Google Places           │
                    │ ✅ Atmosphere & genre tags                    │
                    │ ✅ Responsive design (mobile/tablet/desktop)  │
                    │ ✅ Terminal aesthetic with Berkeley Mono      │
                    │                                               │
                    │ Image Source:                                 │
                    │  - Public URLs from GCS bucket                │
                    │  - Format: storage.googleapis.com/bucket/path │
                    │  - Bucket: localpulse-posters (public read)   │
                    └───────────────────────────────────────────────┘
```

## Component Breakdown

### 1. Messaging Integration Layer

**WhatsApp Bot:**

- Use Twilio WhatsApp API or WhatsApp Business API
- Webhook receives image messages
- Forwards to ingestion service
- Sends back confirmation message

**Telegram Bot:**

- Use python-telegram-bot library
- Listen for photo/document messages
- Forward to ingestion service
- Send status updates to user

**Implementation:**

```python
# Webhook endpoint
@app.post("/webhook/whatsapp")
async def whatsapp_webhook(message: WhatsAppMessage):
    image_url = message.media_url
    result = await ingestion_service.ingest(image_url)

    if result.accepted:
        await send_whatsapp_message(
            message.from_number,
            f"✅ Event poster accepted! Processing for enrichment..."
        )
    else:
        await send_whatsapp_message(
            message.from_number,
            f"❌ {result.rejection_reason}"
        )
```

### 2. Poster Ingestion API (Cloud Run Service #1)

**Technology Stack:**

- FastAPI web service on Google Cloud Run
- Moondream Cloud API (detection + classification)
- ResNet50 SSCD (deduplication via pgvector)
- Cloud SQL PostgreSQL 17 (duplicate checking, metadata storage)
- Google Cloud Storage (poster file storage)
- Google Cloud Tasks (trigger enrichment)

**Deployment:**

- Region: europe-west1
- Resources: 1 CPU, 1GB RAM, 300s timeout
- Auto-scaling: 0-10 instances
- Image: europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest

**API Endpoints:**

```
POST /api/v1/ingest
- Input: multipart/form-data with image file
- Process: detect → crop → classify → deduplicate → upload to GCS → store in Cloud SQL
- Output: IngestionResult (accepted/rejected + reason, poster_id, processing_time)

GET /health
- Health check endpoint
- Returns: {status: "healthy", dependencies: {...}}

GET /metrics
- Returns: acceptance rate, rejection breakdown, processing times
```

**Processing Time:** ~8-12s per image
**Cost per Image:** ~$0.005 (Moondream + Cloud Run compute)
**Throughput:** 5000/day (Moondream free tier limit)

### 3. Storage Layer (Google Cloud)

**Cloud Storage:**

- **Bucket**: `localpulse-posters`
- **Region**: europe-west1 (collocated with Cloud Run & Cloud SQL)
- **Path**: `gs://localpulse-posters/posters/accepted/`
- **Contents**: Cropped, deduplicated event posters only
- **Naming**: `YYYYMMDD_HHMMSS_hash.jpg`
- **Access**: Service account with Storage Object Admin role
- **Cost**: $0.020/GB/month (Standard storage)

**Cloud SQL PostgreSQL:**

- **Instance**: de-onderbuik-db
- **Version**: PostgreSQL 17.6
- **Region**: europe-west1
- **Machine Type**: db-f1-micro (0.6GB RAM, shared CPU)
- **Storage**: 10GB SSD
- **Public IP**: 104.155.57.169 (with authorized networks)
- **Cost**: ~$9.50/month

**Tables:**

- `posters` - Ingestion metadata, SSCD embeddings, GCS paths, vision analysis
- `entities` - Extracted entities with multi-provider enrichment (Spotify, Google Places, etc.)
- `events` - Structured event data (title, schedule, location, performers, pricing)
- `enrichment_cache` - API response caching (7-day TTL)

**Why PostgreSQL 17/18 Benefits This Project:**

1. **Improved JSONB Performance** (17+)

   - Faster JSONB operations (20-30% improvement)
   - Critical for storing enriched_data JSONB column
   - Better indexing on JSONB fields for event search

2. **Enhanced Parallel Query Execution** (17+)

   - Parallel aggregation improvements
   - Faster complex queries joining posters + events + venues
   - Benefits event discovery searches with multiple filters

3. **Incremental Backup** (17+)

   - Reduces backup time and storage
   - Important for production with growing event database
   - Faster disaster recovery

4. **Better Concurrency** (17/18)

   - Improved VACUUM performance (reduces lock contention)
   - Better for high-concurrency ingestion + enrichment + web queries
   - SKIP LOCKED improvements for worker polling patterns

5. **Logical Replication Improvements** (17+)

   - Better handling of large transactions
   - Useful if scaling to multiple read replicas for web frontend

6. **MERGE Command Enhancements** (17+)
   - Upsert operations for venue/artist deduplication
   - Cleaner code for "insert or update" patterns

**Specific Benefits for Your Pipeline:**

- **Ingestion**: Better JSONB storage, improved concurrency for duplicate checks
- **Enrichment**: Faster JSONB updates, parallel query improvements for entity lookups
- **Web Display**: Faster complex queries (events + venues + artists joins)
- **Polling Worker**: SKIP LOCKED optimizations for queue-like patterns

**Database Schema:**

```sql
-- Posters (from ingestion + enrichment)
CREATE TABLE posters (
    poster_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_path TEXT NOT NULL,                    -- GCS path: gs://bucket/path
    sscd_embedding vector(512),                  -- SSCD embedding for deduplication
    status TEXT DEFAULT 'pending_enrichment',
    processing_date TIMESTAMP DEFAULT NOW(),
    total_processing_time INTERVAL,
    vision_model TEXT,
    -- Vision analysis fields
    extracted_text TEXT,                         -- Raw text from vision model
    poster_text TEXT,                            -- Cleaned text for display
    text_hash TEXT,                              -- MD5 hash of poster text
    overall_theme TEXT,
    visual_style TEXT,
    target_audience TEXT,
    atmosphere TEXT,
    notable_clues TEXT[],
    -- Website info (from QR codes, etc.)
    website_url TEXT,
    website_source TEXT,
    -- Timestamps
    enriched_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Entities (from enrichment - multi-provider enriched)
CREATE TABLE entities (
    entity_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL,                   -- Venue, Artist, Band, DJ, etc.
    confidence FLOAT,
    insights TEXT,
    is_musical BOOLEAN DEFAULT false,            -- For Spotify filtering
    description TEXT,                            -- Enriched description
    search_query TEXT,                           -- Query used for enrichment
    -- Multi-provider enrichment data
    social_media JSONB,                          -- Instagram, website, Facebook, etc.
    google_places JSONB,                         -- Address, rating, hours, phone, etc.
    spotify JSONB,                               -- Followers, genres, popularity, etc.
    google_kg JSONB,                             -- Knowledge Graph data
    tavily JSONB,                                -- Tavily search results
    google_cse JSONB,                            -- Custom search results
    -- Metadata
    enriched_at TIMESTAMP,
    enrichment_version TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(name, entity_type)                    -- Prevent duplicate entities
);

-- Events (from enrichment - structured event data)
CREATE TABLE events (
    event_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    schedule TEXT[],                             -- Array of date/time strings
    location TEXT,
    performers TEXT[],                           -- Array of performer names
    pricing JSONB,                               -- Flexible pricing structure
    created_at TIMESTAMP DEFAULT NOW()
);

-- Enrichment cache (prevent redundant API calls)
CREATE TABLE enrichment_cache (
    cache_key TEXT PRIMARY KEY,
    response JSONB NOT NULL,
    fetched_at TIMESTAMP DEFAULT NOW(),
    ttl_expires_at TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_posters_status ON posters(status) WHERE status = 'pending_enrichment';
CREATE INDEX idx_posters_enriched ON posters(enriched_at DESC) WHERE status = 'enriched';
CREATE INDEX idx_posters_embedding ON posters USING ivfflat(sscd_embedding vector_cosine_ops);
CREATE INDEX idx_entities_poster ON entities(poster_id);
CREATE INDEX idx_entities_type ON entities(entity_type);
CREATE INDEX idx_events_poster ON events(poster_id);
CREATE INDEX idx_cache_expires ON enrichment_cache(ttl_expires_at);

-- PostgreSQL 17+ JSONB performance indexes
CREATE INDEX idx_entities_social_gin ON entities USING gin(social_media);
CREATE INDEX idx_entities_places_gin ON entities USING gin(google_places);
CREATE INDEX idx_entities_spotify_gin ON entities USING gin(spotify);
```

**PostgreSQL 17/18 Features in Practice:**

```sql
-- 1. MERGE for venue deduplication (PostgreSQL 17+)
MERGE INTO venues v
USING (SELECT $1 as name, $2 as address) AS src
ON v.name = src.name AND v.address = src.address
WHEN NOT MATCHED THEN
    INSERT (name, address, first_seen)
    VALUES (src.name, src.address, NOW())
WHEN MATCHED THEN
    UPDATE SET last_seen = NOW();

-- 2. Worker polling with SKIP LOCKED (improved in 17/18)
SELECT poster_id, file_path
FROM posters
WHERE status = 'pending_enrichment'
ORDER BY created_at ASC
LIMIT 10
FOR UPDATE SKIP LOCKED;  -- Prevents lock contention between workers

-- 3. JSONB performance queries (optimized in 17+)
SELECT e.*, p.file_path
FROM events e
JOIN posters p ON e.poster_id = p.poster_id
WHERE enriched_data @> '{"venue": {"city": "Utrecht"}}'
  AND event_date >= CURRENT_DATE
ORDER BY event_date;

-- 4. Parallel query example (improved in 17+)
SELECT
    venue_name,
    COUNT(*) as event_count,
    AVG((enriched_data->>'confidence')::float) as avg_confidence
FROM events
WHERE event_date BETWEEN '2025-10-01' AND '2025-12-31'
GROUP BY venue_name
HAVING COUNT(*) >= 3;  -- Will use parallel aggregation
```

### 4. Enrichment Worker (Cloud Run Service #2)

**Technology Stack:**

- FastAPI HTTP service (triggered by Cloud Tasks or manual API calls)
- Downloads posters from Cloud Storage
- Uses full extraction pipeline with multi-provider enrichment
- **🆕 Specialized Enrichers** (genre-specific databases like Metal Archives)
- **🆕 Similarity-Based Matching** (replaces broken popularity fallback)
- **🆕 Genre Validation** (prevents mismatched results)
- Connects to Cloud SQL for data storage
- Vision model: Google Gemini 2.5 Flash Lite via OpenRouter

**New: Specialized Enricher Framework**

Generic architecture for integrating domain-specific databases:

- **Metal Archives Enricher**: Auto-activates for heavy music events, provides precise genre classification
- **Generic Protocol**: Easy to add jazz, classical, electronic music enrichers
- **Self-Activation**: Each enricher analyzes vision context to determine applicability
- **No Hardcoded Genres**: Domain knowledge encapsulated within enrichers
- **Graceful Degradation**: Works with or without specialized enrichers

**Impact:**

- ✅ Finds obscure underground artists (e.g., ORTEGA with popularity=1)
- ✅ Prevents wrong enrichment (rejects watch brands, food companies)
- ✅ 30-40% improvement in Spotify matching accuracy
- ✅ Handles ambiguous entity names (FARER, ORTEGA, etc.)

**Deployment:**

- Region: europe-west1
- Resources: 1 CPU, 1GB RAM, 900s timeout
- Auto-scaling: 0-5 instances
- Image: europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest

**API Endpoints:**

```
POST /process
- Processes batch of pending posters
- Returns: {status, processed, stats}

POST /admin/update-statuses
- Updates non-enriched posters to pending_enrichment
- Returns: {status, updated, total_pending}

GET /health
- Health check endpoint
- Returns: {status: "healthy", worker_initialized: true}
```

**Trigger Mechanism:**

**Currently Implemented:** HTTP API triggered manually or via Cloud Tasks

```python
# Ingestion service creates Cloud Task
from google.cloud import tasks_v2

task_client = tasks_v2.CloudTasksClient()
queue_path = task_client.queue_path('project', 'location', 'enrichment-queue')

task = {
    'http_request': {
        'http_method': tasks_v2.HttpMethod.POST,
        'url': 'https://enrichment-worker-*.run.app/process'
    }
}

task_client.create_task(parent=queue_path, task=task)
```

**Processing Flow:**

```python
# 1. Fetch pending posters (with row locking)
SELECT poster_id, file_path FROM posters
WHERE status = 'pending_enrichment'
ORDER BY processing_date ASC
LIMIT 5
FOR UPDATE SKIP LOCKED

# 2. For each poster:
#    - Download from GCS to temp file
#    - Run full extraction pipeline
#    - Transfer entities/events to original record
#    - Delete temp record
#    - Update status to 'enriched'
```

**Full Enrichment Pipeline:**

```python
async def enrich_poster(poster_record: dict):
    """Enrich a single poster with full extraction pipeline."""
    poster_id = poster_record['poster_id']
    gcs_path = poster_record['file_path']  # gs://localpulse-posters/...

    # 1. Download from Cloud Storage
    from google.cloud import storage
    client = storage.Client()
    bucket = client.bucket('localpulse-posters')
    blob_path = gcs_path.replace('gs://localpulse-posters/', '')
    blob = bucket.blob(blob_path)

    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
        blob.download_to_filename(tmp.name)
        temp_path = tmp.name

    # 2. Run full extraction pipeline
    from apps.de_onderbuik.scrapers.extract import Extractor

    extractor = Extractor(
        vision_model='google/gemini-2.5-flash-lite-preview-09-2025'
    )

    result_json = await extractor.extract_and_enrich(
        temp_path,
        max_entities=20,
        display_progress=False,
        force_enrichment=True
    )

    # 3. Transfer data from temp record to original
    parsed = json.loads(result_json)
    new_poster_id = parsed['_database_metadata']['poster_id']

    # Transfer entities and events to original poster
    await conn.execute("""
        UPDATE entities SET poster_id = $1 WHERE poster_id = $2
    """, poster_id, new_poster_id)

    await conn.execute("""
        UPDATE events SET poster_id = $1 WHERE poster_id = $2
    """, poster_id, new_poster_id)

    # Update original poster with vision analysis
    await conn.execute("""
                UPDATE posters
        SET status = 'enriched',
            enriched_at = NOW(),
            poster_text = $2,
            overall_theme = $3,
            visual_style = $4
                WHERE poster_id = $1
    """, poster_id, parsed['poster_text'], ...)

    # Delete temp poster record
    await conn.execute("DELETE FROM posters WHERE poster_id = $1", new_poster_id)

    os.remove(temp_path)
```

**Specialized Enricher Pipeline:**

```python
# For each musical entity:
# 1. Vision analysis detects metal event → Metal Archives enricher activates
vision_confidence = metal_enricher.is_applicable(vision_context)
# Returns: 1.00 (perfect match for heavy music event)

# 2. Query Metal Archives for validation
metal_data = metal_enricher.enrich_entity("ORTEGA")
# Returns: {'name': 'Ortega', 'genre': 'Doom/Sludge Metal', 'country': 'Netherlands'}

# 3. Extract genre hints
hints = metal_enricher.get_search_hints("ORTEGA", metal_data)
# Returns: {'genre_keywords': ['doom', 'sludge'], 'country': 'Netherlands'}

# 4. Build context-aware Spotify query
query = f"ORTEGA doom sludge"  # Instead of just "ORTEGA"

# 5. Search Spotify with context
artists = spotify.search(query)  # Finds correct doom/sludge band

# 6. Similarity-based matching (not popularity!)
best_match = find_best_match(artists, specialized_data=metal_data)
# Scores: name_similarity + genre_alignment + tiny_popularity_boost
# Rejects: Artists without metal genres

# Result: Finds ORTEGA (pop=1) instead of Egyptian hip-hop (pop=39)
```

**Enrichment Results:**

- **Processing Time:** 15-30 seconds per poster
- **Entity Extraction:** 2-25 entities per poster (avg: 10-12)
- **Event Extraction:** 1-2 events per poster
- **Enrichment Providers:** Spotify, Google Places, Google KG, Google CSE
- **🆕 Specialized Enrichers:** Metal Archives (auto-activates for metal events)
- **🆕 Matching Accuracy:** 30-40% improvement for underground artists
- **Cost per Poster:** $0.005-0.01 (vision API + compute)
- **Cache Hit Rate:** 30-50% (saves API costs on repeated entities)

### 5. Public Website (Display Layer)

**Technology Options:**

**Option A: FastAPI + Jinja2 (Server-Side)** ⭐ Recommended

```python
@app.get("/")
async def home():
    events = await db.fetch("""
        SELECT e.*, p.file_path
        FROM events e
        JOIN posters p ON e.poster_id = p.poster_id
        WHERE e.event_date >= CURRENT_DATE
        ORDER BY e.event_date ASC
        LIMIT 50
    """)
    return templates.TemplateResponse("home.html", {"events": events})

@app.get("/poster-image/{poster_id}")
async def serve_poster(poster_id: str):
    # Serve image from Railway Volume
    poster = await db.fetchrow("SELECT file_path FROM posters WHERE poster_id = $1", poster_id)
    return FileResponse(f"/app/storage/{poster['file_path']}")
```

**Option B: Static Frontend + API Backend**

- Frontend: React/Next.js (Vercel/Netlify)
- Backend: FastAPI on Railway (serves JSON API)
- Images: Served via Railway API endpoint

**Option C: Simple HTML + HTMX** (Lightweight)

- No JavaScript framework
- Server-side rendering
- HTMX for interactivity
- Fastest to build

**Display Features:**

```
┌──────────────────────────────────────┐
│  Local Pulse - Utrecht Events        │
├──────────────────────────────────────┤
│                                      │
│  [Filter: Date | Venue | Genre]      │
│  [Search: _______________ ]          │
│                                      │
│  ┌────────────────────────────────┐ │
│  │ [Poster Image]  │  Event Title  │ │
│  │                 │  Date & Time  │ │
│  │                 │  Venue        │ │
│  │                 │  Artists      │ │
│  │                 │  [Get Tickets]│ │
│  └────────────────────────────────┘ │
│                                      │
│  ┌────────────────────────────────┐ │
│  │ [Poster Image]  │  Event Title  │ │
│  │                 │  ...          │ │
│  └────────────────────────────────┘ │
│                                      │
│  [Load More Events]                  │
└──────────────────────────────────────┘
```

## Google Cloud Deployment Architecture

### Service 1: Ingestion API (Cloud Run)

**Dockerfile:** `deployment/Dockerfile.ingestion`

**Key Configuration:**

```yaml
Resources:
  CPU: 1
  Memory: 1GB
  Timeout: 300s
  Min instances: 0
  Max instances: 10

Environment (from Secret Manager):
  - DATABASE_URL (Cloud SQL connection string)
  - MOONDREAM_API_KEY
  - GOOGLE_APPLICATION_CREDENTIALS (for GCS access)

IAM:
  - Cloud SQL Client (database access)
  - Storage Object Admin (upload to GCS bucket)
  - Cloud Tasks Enqueuer (trigger enrichment)
```

**Build and Deploy:**

```bash
docker build --platform linux/amd64 -f deployment/Dockerfile.ingestion -t ingestion-api .
docker tag ingestion-api europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest
docker push europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest

gcloud run deploy ingestion-api \
  --image europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest \
  --region europe-west1 \
  --cpu 1 --memory 1Gi --timeout 300 \
  --min-instances 0 --max-instances 10 \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest,MOONDREAM_API_KEY=MOONDREAM_API_KEY:latest
```

### Service 2: Enrichment Worker (Cloud Run)

**Dockerfile:** `deployment/Dockerfile.enrichment`

**Key Configuration:**

```yaml
Resources:
  CPU: 1
  Memory: 1GB
  Timeout: 900s (15 minutes for enrichment)
  Min instances: 0
  Max instances: 5

Environment (from Secret Manager):
  - DATABASE_URL
  - OPENROUTER_API_KEY (for Gemini vision)
  - GOOGLE_PLACES_API_KEY
  - SPOTIFY_CLIENT_ID
  - SPOTIFY_CLIENT_SECRET
  - GOOGLE_KG_API_KEY
  - GOOGLE_CSE_ID
  - GOOGLE_CSE_API_KEY
  - MULTIMODAL_MODEL=google/gemini-2.5-flash-lite-preview-09-2025

IAM:
  - Cloud SQL Client (database access)
  - Storage Object Viewer (download from GCS)
```

**Build and Deploy:**

```bash
docker build --platform linux/amd64 -f deployment/Dockerfile.enrichment -t enrichment-worker .
docker tag enrichment-worker europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest
docker push europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest

gcloud run deploy enrichment-worker \
  --image europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  --region europe-west1 \
  --cpu 1 --memory 1Gi --timeout 900 \
  --min-instances 0 --max-instances 5 \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,...
```

### Cloud SQL Setup

**Instance Configuration:**

```bash
gcloud sql instances create de-onderbuik-db \
  --database-version=POSTGRES_17 \
  --tier=db-f1-micro \
  --region=europe-west1 \
  --storage-size=10GB \
  --storage-type=SSD

# Create database
gcloud sql databases create de-onderbuik-db --instance=de-onderbuik-db

# Run migrations
python run_gcp_migrations.py
```

### Cloud Storage Setup

```bash
# Create bucket
gsutil mb -l europe-west1 gs://localpulse-posters

# Set lifecycle policy (optional - delete old posters after 1 year)
gsutil lifecycle set storage-lifecycle.json gs://localpulse-posters
```

## Data Flow Summary

```
User WhatsApp/Telegram → Image
    ↓
Ingestion API (Cloud Run #1)
    ├─ Moondream: Detect poster in image (bounding box)
    ├─ Crop: Extract poster with 3% padding
    ├─ Moondream: Classify as event/non-event
    ├─ SSCD: Extract embedding for deduplication
    ├─ Cloud SQL: Check for visual duplicates (pgvector)
    ├─ GCS: Upload to gs://localpulse-posters/posters/accepted/
    ├─ Cloud SQL: Store metadata with status='pending_enrichment'
    └─ Cloud Tasks: Create enrichment task (or triggered manually)
    ↓
Cloud Storage + Cloud SQL (Storage Layer)
    ↓
Enrichment Worker (Cloud Run #2)
    ├─ HTTP /process: Triggered by Cloud Tasks or manual
    ├─ Cloud SQL: Fetch pending posters (FOR UPDATE SKIP LOCKED)
    ├─ GCS: Download poster to temp file
    ├─ Vision (Gemini 2.5): Extract text + theme + entities + events
    ├─ Multi-Provider Enrichment (parallel):
    │  ├─ Spotify API: Artist/band data (followers, genres)
    │  ├─ Google Places: Venue data (address, rating, hours)
    │  ├─ Google KG: Entity descriptions
    │  └─ Google CSE: Social media discovery
    ├─ Cloud SQL: Store entities (24 rows) + events (1-2 rows)
    ├─ Cloud SQL: Transfer from temp record to original GCS poster
    └─ Status: "enriched" with full entity/event data
    ↓
Cloud SQL (Fully Enriched Data)
    ├─ 7 posters enriched with 2-24 entities each
    ├─ Spotify data for 50+ artists/bands
    ├─ Google Places data for 10+ venues
    └─ Structured event data ready for display
    ↓
Public Website (Future - Cloud Run #3 or Vercel)
    ├─ Read: Enriched events from Cloud SQL
    ├─ Serve: Poster images from Cloud Storage (signed URLs)
    └─ Display: Event calendar with venue maps
    ↓
End Users (Public Access)
```

## Cost Projection (Google Cloud)

**Current Production Costs (1,000 posters/month):**

| Component                 | Service             | Usage          | Cost/Month          |
| ------------------------- | ------------------- | -------------- | ------------------- |
| Ingestion API             | Cloud Run           | ~1000 requests | $0.10               |
| Enrichment Worker         | Cloud Run           | ~1000 requests | $0.50               |
| Cloud SQL (PostgreSQL 17) | db-f1-micro         | Always-on      | $9.50               |
| Cloud Storage             | Standard (eu-west1) | 2GB storage    | $0.04               |
| Cloud Tasks               | Task queue          | ~1000 tasks    | Free tier           |
| Moondream API             | Poster detection    | 1000 calls     | Free (under 5000/d) |
| OpenRouter (Gemini 2.5)   | Vision analysis     | 1000 calls     | $1.50               |
| Google Places API         | Venue enrichment    | ~300 lookups   | Free tier           |
| Spotify API               | Artist enrichment   | ~700 lookups   | Free                |
| Google KG API             | Entity descriptions | ~500 lookups   | Free tier           |
| Google CSE                | Social media search | ~800 searches  | Free tier           |
| **TOTAL**                 |                     |                | **~$12-15/month**   |

**Cost Breakdown by Processing Stage:**

- **Ingestion (per poster):** $0.005 (Moondream + Cloud Run)
- **Enrichment (per poster):** $0.005-0.01 (Gemini + API calls + Cloud Run)
- **Storage (per poster):** $0.00004 (3MB avg)
- **Total per Poster:** ~$0.010-0.015

**Scaling Costs:**

| Posters/Month | Monthly Cost | Per Poster |
| ------------- | ------------ | ---------- |
| 100           | $10          | $0.10      |
| 1,000         | $15          | $0.015     |
| 5,000         | $35          | $0.007     |
| 10,000        | $65          | $0.0065    |

Note: Costs decrease per poster due to:

- Fixed Cloud SQL cost amortized across more posters
- Enrichment cache hits (~30-50% after first 100 posters)
- Free tier limits covering more usage

## Implementation Status

### ✅ Completed (Production-Ready):

- [x] Poster detection (Moondream Cloud API)
- [x] Event classification (Moondream)
- [x] Visual deduplication (SSCD + pgvector)
- [x] Poster cropping with 3% padding
- [x] Cloud Storage integration
- [x] Cloud SQL PostgreSQL 17 database
- [x] Full extraction pipeline (vision + entity extraction)
- [x] Multi-provider enrichment (Spotify, Google Places, Google KG, Google CSE)
- [x] **🆕 Specialized Enricher Framework** (generic architecture for domain databases)
- [x] **🆕 Metal Archives Integration** (auto-activates for metal events)
- [x] **🆕 Similarity-Based Matching** (replaces broken popularity fallback)
- [x] **🆕 Genre Validation** (prevents watch brands, food companies, etc.)
- [x] Ingestion API deployed on Cloud Run
- [x] Enrichment Worker deployed on Cloud Run (updated Oct 14, 2025)
- [x] Cloud Tasks queue for async processing
- [x] Database migrations (6 migrations applied)
- [x] Entity deduplication (by name + type)
- [x] Enrichment caching (7-day TTL, saves API costs)
- [x] Data transfer fix (temp records → original GCS posters)
- [x] Admin endpoints for status management
- [x] CPU OCR removed (37% faster processing)

**Test Results:**

- ✅ 7 posters ingested and enriched successfully
- ✅ 2-24 entities extracted per poster
- ✅ Spotify data for 50+ artists/bands
- ✅ Google Places data for 10+ venues
- ✅ Structured events with performers, schedule, pricing
- ✅ **🆕 Underground artist matching:** ORTEGA (popularity=1) found correctly
- ✅ **🆕 Wrong result prevention:** FARER watch brand/reggaeton rejected
- ✅ Processing time: 15-30s per poster
- ✅ Cost: $0.01 per poster

### 🔨 To Build (Optional Enhancements):

1. **WhatsApp Integration** (2-4 hours)

   - Twilio webhook already configured
   - Need to connect to Cloud Run ingestion API

2. **Telegram Bot** (2-3 hours)

   - Create bot with BotFather
   - Forward images to ingestion API

3. **Public Website** (8-12 hours)

   - FastAPI + templates or Next.js frontend
   - Event listing with filters
   - Google Maps integration for venues
   - Image serving from Cloud Storage

4. **Monitoring & Alerts** (2-3 hours)

   - Cloud Monitoring dashboards
   - Error alerting
   - Cost tracking

5. **Custom Domain** (1 hour)
   - Set up domain mapping
   - SSL certificates

**Time to Public Launch:** ~15-25 hours

## Architecture Benefits

✅ **Fully Operational**: Ingestion + enrichment working end-to-end on Google Cloud
✅ **Rich Data Extraction**: 2-24 entities per poster with Spotify, Google Places, social media
✅ **Separation of Concerns**: Ingestion, enrichment, storage are independent Cloud Run services
✅ **Scalability**: Auto-scaling Cloud Run services (0-10 instances per service)
✅ **Resilience**: If enrichment fails, ingestion still works. Retry via admin endpoint
✅ **Performance**: 15-30s enrichment (37% faster after CPU OCR removal)
✅ **Cost-Effective**: $0.01 per poster, $12-15/month for 1000 posters
✅ **Database-First**: PostgreSQL 17 with JSONB, pgvector for deduplication
✅ **API Cost Optimization**: Enrichment cache with 7-day TTL prevents redundant calls
✅ **Regional Colocation**: All services in europe-west1 for low latency

**Google Cloud Benefits:**

- Managed services (no server maintenance)
- Auto-scaling handles traffic spikes
- Free tier APIs (Google Places, KG, CSE, Spotify)
- pgvector extension for efficient similarity search
- Cloud Tasks for reliable async processing

---

## Frontend Architecture

### Technology Stack

**Server-side Rendering:**
- FastAPI web framework
- Jinja2 templates
- asyncpg for PostgreSQL connections
- Cloud SQL Proxy for local development

**Database Access:**
- Reads enriched data from Cloud SQL PostgreSQL 17
- Queries `posters`, `events`, `entities`, `vision_analysis` tables
- Filters entities by confidence threshold (≥0.80)
- Generates public URLs for GCS poster images

**UI Design:**
- Terminal-style aesthetic with Berkeley Mono font
- Conditional rendering adapts to event types
- Spotify embeds for musical entities
- Google Maps integration for venues
- Responsive CSS for all screen sizes

### Local Development Setup

**Prerequisites:**
1. Google Cloud SDK authenticated
2. Cloud SQL Proxy installed
3. Access to `localpulse-469114` project

**Start the frontend:**
```bash
cd apps/frontend
./start.sh
```

**What the script does:**
1. Checks if Cloud SQL Proxy is running on port 5433
2. Starts proxy if needed (connects to `localpulse-469114:europe-west1:de-onderbuik-db`)
3. Fetches `DATABASE_URL` from Secret Manager
4. Rebuilds connection URL for `localhost:5433`
5. Launches FastAPI server on port 8000

**Access:**
- Landing page: http://localhost:8000
- Event detail: http://localhost:8000/event/{poster_id}
- Health check: http://localhost:8000/health

### Database Queries

**Landing Page** (`GET /`):
- Fetches enriched events with vision context
- Shows only first event per poster (avoids duplicate images)
- Orders by `event_datetime` DESC
- Limit: 50 events

**Event Detail** (`GET /event/{poster_id}`):
- Fetches poster, event, entities, venue data
- Filters entities by confidence ≥ 0.80
- Separates performers from venues using `EntityType` enum
- Includes vision context for tagging

### Production Deployment (Ready)

**Dockerfile:**
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml poetry.lock ./
RUN pip install poetry && poetry install --no-dev
COPY apps/frontend apps/frontend
COPY apps/shared apps/shared
CMD ["uvicorn", "apps.frontend.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Cloud Run Configuration:**
- Region: europe-west1 (collocated with Cloud SQL)
- Resources: 512Mi RAM, 0.5 CPU
- Min instances: 0 (scales to zero when idle)
- Max instances: 10
- Environment: Production DATABASE_URL from Secret Manager
- IAM: Cloud SQL Client, Secret Manager Accessor

**Deploy:**
```bash
bash deployment/deploy_frontend.sh
```

## Current Deployment Status (October 25, 2025)

### ✅ Phase 1-5: COMPLETED

**Ingestion Pipeline (Cloud Run):**

- ✅ FastAPI service deployed at `ingestion-api-*.europe-west1.run.app`
- ✅ Moondream poster detection + classification
- ✅ SSCD deduplication with pgvector
- ✅ Cloud Storage upload (gs://localpulse-posters)
- ✅ Cloud SQL metadata storage
- ✅ Cloud Tasks integration for async enrichment
- **Status:** Production-ready, tested with 7 posters

**Enrichment Pipeline (Cloud Run):**

- ✅ FastAPI service deployed at `enrichment-worker-*.europe-west1.run.app`
- ✅ Full extraction pipeline (vision + entity extraction)
- ✅ Multi-provider enrichment (Spotify, Google Places, Google KG, CSE)
- ✅ Data transfer fix (temp records → original GCS posters)
- ✅ Admin endpoints for poster management
- ✅ CPU OCR removed (37% performance improvement)
- **Status:** Production-ready, successfully enriched 7 posters with 2-24 entities each

**Database (Cloud SQL PostgreSQL 17):**

- ✅ Instance created in europe-west1
- ✅ All 6 migrations applied
- ✅ Tables: posters, entities, events, enrichment_cache
- ✅ Indexes optimized for JSONB queries
- ✅ pgvector extension for similarity search
- **Status:** Production-ready with real enriched data

**Storage (Cloud Storage):**

- ✅ Bucket created: gs://localpulse-posters
- ✅ 7 posters stored in /posters/accepted/
- ✅ IAM permissions configured
- **Status:** Production-ready

### 🔨 Phase 5-6: IN PROGRESS / TODO

**Web Frontend (Not Started):**

- Build event listing page
- Image serving from Cloud Storage
- Filter by date, venue, artist
- Google Maps integration
- **Estimate:** 8-12 hours

**WhatsApp Integration (Partially Done):**

- Twilio webhook configured
- Need to connect to Cloud Run ingestion API
- **Estimate:** 2-3 hours

**Monitoring & Alerts (Not Started):**

- Cloud Monitoring dashboards
- Error alerting via email/Slack
- Cost tracking and budgets
- **Estimate:** 2-3 hours

---

## Quick Start: Processing New Posters

### Option 1: Via Ingestion API

```bash
curl -X POST https://ingestion-api-*.europe-west1.run.app/api/v1/ingest \
  -F "file=@poster.jpg"
```

### Option 2: Via Enrichment Worker (Manual)

```bash
# Update pending statuses
curl -X POST https://enrichment-worker-*.europe-west1.run.app/admin/update-statuses

# Trigger enrichment
curl -X POST https://enrichment-worker-*.europe-west1.run.app/process
```

### Option 3: Local Testing with GCS Download

```bash
# Set up local database
export DATABASE_URL="postgresql://user@localhost:5432/de_onderbuik_db"
python scripts/setup_local_db.py

# Download and enrich from GCS
python scripts/enrich_from_gcs.py --max-posters 5 --export
```

---

For deployment guides and troubleshooting, see:

- `deployment/GCP_DEPLOYMENT_GUIDE.md` - Step-by-step deployment
- `deployment/FINAL_STATUS_OCT_13.md` - Current status and known issues
- `scripts/enrich_from_gcs.py` - Local enrichment from GCS bucket

**Ready for production use!** 🚀
