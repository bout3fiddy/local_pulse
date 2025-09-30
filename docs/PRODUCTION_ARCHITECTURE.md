# Production Architecture - Local Pulse Event Discovery

## System Overview

Complete end-to-end pipeline for ingesting event posters via messaging apps, detecting and cropping posters, enriching metadata, and displaying events on a public-facing website.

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
            └───────┬────────┘             └───────┬────────┘
                    │                               │
                    └───────────────┬───────────────┘
                                    │
                                    │ Send image
                                    │
┌─────────────────────────────────────────────────────────────────────┐
│              COMPONENT 1: POSTER INGESTION SERVICE                   │
│                    (Railway Container #1)                            │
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
                    │ Step 5: Store to Railway Volume               │
                    │ - Save cropped image to volume                │
                    │ - Store metadata + embedding in PostgreSQL    │
                    │ - Status: "pending_enrichment"                │
                    └───────────────┬───────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    STORAGE LAYER (Railway)                           │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌────────────────────────────┐  ┌──────────────────────────────┐  │
│  │  Railway Volume             │  │  PostgreSQL Database         │  │
│  │  /app/storage/posters/      │  │  (Railway Managed)           │  │
│  ├────────────────────────────┤  ├──────────────────────────────┤  │
│  │                             │  │  posters table:              │  │
│  │  20250930_abc123.jpg        │  │  - poster_id (UUID)          │  │
│  │  20250930_def456.jpg        │  │  - file_path (volume path)   │  │
│  │  20250930_ghi789.jpg        │  │  - sscd_embedding (2048-dim) │  │
│  │  ...                        │  │  - status: pending_enrichment│  │
│  │                             │  │  - created_at                │  │
│  │  Mounted at:                │  │                              │  │
│  │  /app/storage               │  │  events table:               │  │
│  │                             │  │  - event_id (UUID)           │  │
│  │  Size: 5 GB (Hobby)         │  │  - poster_id (FK)            │  │
│  │  Cost: $0.15/GB/month       │  │  - enriched_data (JSONB)     │  │
│  │                             │  │  - venue, artists, date      │  │
│  └────────────────────────────┘  │  - status: enriched          │  │
│                                   └──────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Watch for pending_enrichment
                                    │
┌─────────────────────────────────────────────────────────────────────┐
│           COMPONENT 2: ENRICHMENT PROCESSING SERVICE                 │
│                    (Railway Container #2)                            │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Trigger Options:                              │
                    │ A. Periodic polling (every 1-5 minutes)       │
                    │ B. Database trigger (PostgreSQL NOTIFY)       │
                    │ C. File watcher (inotify on volume)          │
                    │ D. Message queue (Redis/Railway)             │
                    └───────────────┬───────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Query PostgreSQL for Pending Posters          │
                    │ SELECT * FROM posters                         │
                    │ WHERE status = 'pending_enrichment'           │
                    │ ORDER BY created_at ASC                       │
                    │ LIMIT 10                                      │
                    └───────────────┬───────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ For Each Poster:                              │
                    │                                               │
                    │ 1. Read cropped image from Railway Volume     │
                    │    path = row['file_path']                    │
                    │    image = open(f"/app/storage/{path}")       │
                    │                                               │
                    │ 2. Run Enrichment Pipeline                    │
                    │    - Vision analysis (Gemini Flash Lite)      │
                    │    - Entity extraction                        │
                    │    - Venue lookup (Google Places)             │
                    │    - Artist lookup (Spotify/web search)       │
                    │    - Date/time extraction                     │
                    │                                               │
                    │ 3. Store Enriched Data                        │
                    │    INSERT INTO events (...)                   │
                    │    UPDATE posters SET status='enriched'       │
                    │                                               │
                    │ 4. Mark as Complete                           │
                    └───────────────┬───────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    ENRICHED DATA IN POSTGRESQL                       │
├─────────────────────────────────────────────────────────────────────┤
│  events table (ready for display)                                   │
│  - event_id, poster_id                                              │
│  - title, description                                               │
│  - venue_name, venue_address, venue_coords                          │
│  - artists (array)                                                  │
│  - event_date, event_time                                           │
│  - ticket_url, price_info                                           │
│  - enrichment_confidence                                            │
│  - created_at, updated_at                                           │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ Read enriched events
                                    │
┌─────────────────────────────────────────────────────────────────────┐
│              COMPONENT 3: PUBLIC WEBSITE                             │
│                    (Hosted Anywhere)                                 │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Web Frontend (Options):                       │
                    │                                               │
                    │ A. Static site + API (Vercel/Netlify)        │
                    │    - Frontend: Next.js / React                │
                    │    - API: Railway backend serves events       │
                    │                                               │
                    │ B. Server-side rendering (Railway)            │
                    │    - FastAPI + Jinja2 templates               │
                    │    - Render HTML directly                     │
                    │                                               │
                    │ C. Simple HTML + HTMX (Railway)               │
                    │    - Lightweight, minimal JS                  │
                    │    - Server-side partial rendering            │
                    └───────────────┬───────────────────────────────┘
                                    │
                    ┌───────────────▼───────────────────────────────┐
                    │ Display Features:                             │
                    │                                               │
                    │ - Scrollable event feed                       │
                    │ - Poster image + metadata side-by-side        │
                    │ - Filter by: date, venue, genre               │
                    │ - Search by: artist, venue, keywords          │
                    │ - Map view (venue coordinates)                │
                    │ - Share buttons (social media)                │
                    │                                               │
                    │ Image Source:                                 │
                    │ - Serve from Railway Volume via API           │
                    │ - OR proxy through CDN                        │
                    │ - GET /api/poster-image/{poster_id}           │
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

### 2. Poster Ingestion Service (Container #1)

**Technology Stack:**

- FastAPI web service
- Moondream Cloud API (detection + classification)
- ResNet50 SSCD (deduplication)
- PostgreSQL connection (check duplicates, store metadata)
- Railway Volume mount (store cropped posters)

**API Endpoints:**

```
POST /ingest-poster
- Input: image file or URL
- Process: detect → crop → classify → deduplicate → store
- Output: IngestionResult (accepted/rejected + reason)

GET /ingestion-stats
- Returns: acceptance rate, rejection breakdown, processing times

GET /health
- Health check endpoint
```

**Processing Time:** ~8s per image
**Rate Limit:** 5000/day (Moondream free tier)

### 3. Storage Layer (Railway)

**Railway Volume:**

- **Path**: `/app/storage/posters/accepted/`
- **Size**: 5 GB (Hobby plan)
- **Contents**: Cropped, deduplicated event posters only
- **Naming**: `YYYYMMDD_HHMMSS_hash.jpg`
- **Cost**: Included in Hobby ($5/month) up to 5GB

**PostgreSQL Database (Version 17/18):**

- **Hosted**: Railway Managed PostgreSQL
- **Version**: PostgreSQL 17+ (or 18 when stable)
- **Tables**:
  - `posters` - Ingestion metadata, SSCD embeddings, file paths, status
  - `events` - Enriched event data (venue, artists, date, etc.)
  - `venues` - Deduplicated venue information
  - `artists` - Deduplicated artist information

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
-- Posters (from ingestion)
CREATE TABLE posters (
    poster_id UUID PRIMARY KEY,
    file_path TEXT NOT NULL,              -- Relative path in volume
    sscd_embedding FLOAT[2048],            -- For deduplication
    status TEXT DEFAULT 'pending_enrichment',
    created_at TIMESTAMP DEFAULT NOW(),
    -- Ingestion metadata
    is_event_poster BOOLEAN,
    classification_confidence FLOAT,
    processing_time INTERVAL
);

-- Events (from enrichment)
CREATE TABLE events (
    event_id UUID PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id),
    enriched_data JSONB,                   -- Full enrichment result
    -- Extracted fields for easy querying
    title TEXT,
    venue_name TEXT,
    venue_address TEXT,
    venue_coords POINT,
    event_date DATE,
    event_time TIME,
    artists TEXT[],
    status TEXT DEFAULT 'enriched',
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_events_date ON events(event_date);
CREATE INDEX idx_events_venue ON events(venue_name);
CREATE INDEX idx_posters_status ON posters(status);

-- PostgreSQL 17+ JSONB performance indexes
CREATE INDEX idx_events_enriched_gin ON events USING gin(enriched_data);
CREATE INDEX idx_events_venue_coords ON events USING gist(venue_coords);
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

### 4. Enrichment Processing Service (Container #2)

**Technology Stack:**

- Background worker (separate from ingestion)
- Reads from Railway Volume
- Connects to same PostgreSQL database
- Uses existing enrichment pipeline (Gemini, Google Places, etc.)

**Trigger Mechanism Options:**

**Option A: Periodic Polling** (Simplest)

```python
# Every 1-5 minutes
while True:
    pending = await fetch_pending_posters(limit=10)
    for poster in pending:
        await enrich_and_store(poster)
    await asyncio.sleep(60)  # 1 minute
```

**Option B: PostgreSQL NOTIFY/LISTEN** (Event-Driven)

```python
# In ingestion service after storing poster:
await conn.execute("NOTIFY new_poster, 'poster_id'")

# In enrichment service:
async with conn.transaction():
    await conn.add_listener('new_poster', handle_new_poster)
```

**Option C: File System Watcher** (inotify)

```python
# Watch Railway Volume for new files
from watchdog.observers import Observer

observer = Observer()
observer.schedule(PosterHandler(), "/app/storage/posters/accepted")
observer.start()
```

**Option D: Message Queue** (Most Robust)

```python
# Use Railway Redis or managed queue
# Ingestion → Push to queue
# Enrichment → Pop from queue and process
```

**Recommendation:** Start with **Option A (Polling)** for simplicity. Migrate to **Option B (NOTIFY)** when scaling.

**Processing:**

```python
async def enrich_pending_posters():
    """Background worker for enrichment."""
    while True:
        # Fetch pending posters
        pending = await db.fetch("""
            SELECT poster_id, file_path
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY created_at ASC
            LIMIT 10
        """)

        for poster in pending:
            # Read cropped image from volume
            image_path = f"/app/storage/{poster['file_path']}"

            # Run enrichment pipeline
            enriched = await enrich_poster(image_path)

            # Store in events table
            await db.execute("""
                INSERT INTO events (poster_id, enriched_data, ...)
                VALUES ($1, $2, ...)
            """, poster['poster_id'], enriched)

            # Update status
            await db.execute("""
                UPDATE posters
                SET status = 'enriched'
                WHERE poster_id = $1
            """, poster['poster_id'])

        # Wait before next poll
        await asyncio.sleep(60)  # 1 minute
```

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

## Deployment Architecture on Railway

### Container 1: Ingestion Service

```yaml
# railway.toml (ingestion-service)
[deploy]
startCommand = "uvicorn main:app --host 0.0.0.0 --port $PORT"

[[volumes]]
mountPath = "/app/storage"
name = "poster-storage"

[build]
builder = "DOCKERFILE"
```

### Container 2: Enrichment Worker

```yaml
# railway.toml (enrichment-worker)
[deploy]
startCommand = "python -m de_onderbuik.workers.enrichment_worker"

[[volumes]]
mountPath = "/app/storage"
name = "poster-storage"  # SAME volume as ingestion service
```

### Container 3: Web Frontend

```yaml
# railway.toml (web-frontend)
[deploy]
startCommand = "uvicorn web:app --host 0.0.0.0 --port $PORT"

[[volumes]]
mountPath = "/app/storage"
name = "poster-storage"  # Read-only access to serve images
```

**Key:** All 3 containers share the **same Railway Volume** for colocation benefits!

## Data Flow Summary

```
User WhatsApp → Image
    ↓
Ingestion Service (Container 1)
    ├─ Moondream: Detect + Classify
    ├─ SSCD: Deduplicate
    ├─ Store: Railway Volume + PostgreSQL
    └─ Status: "pending_enrichment"
    ↓
Railway Volume + PostgreSQL (Storage)
    ↓
Enrichment Worker (Container 2)
    ├─ Poll: Check for pending posters
    ├─ Read: From Railway Volume
    ├─ Enrich: Vision + APIs
    ├─ Store: PostgreSQL events table
    └─ Status: "enriched"
    ↓
PostgreSQL (Enriched Data)
    ↓
Public Website (Container 3)
    ├─ Read: Events from PostgreSQL
    ├─ Serve: Posters from Railway Volume
    └─ Display: Beautiful event listings
    ↓
End Users (Friends & Family)
```

## Cost Projection

**For 1,000 posters/month, 10,000 total:**

| Component            | Service         | Cost                |
| -------------------- | --------------- | ------------------- |
| Ingestion Service    | Railway Hobby   | $5/month (base)     |
| Enrichment Worker    | Railway Hobby   | $5/month (base)     |
| Web Frontend         | Railway Hobby   | $5/month (base)     |
| PostgreSQL           | Railway Managed | ~$5-10/month        |
| Volume Storage (5GB) | Railway         | Included in Hobby   |
| Moondream API        | Free tier       | $0 (under 5000/day) |
| OpenRouter (Gemini)  | Pay-as-go       | ~$1-5/month         |
| Google Places API    | Free tier       | $0 (under quota)    |
| **TOTAL**            |                 | **~$21-30/month**   |

**OR use single container for all 3 services: ~$10-15/month**

## Components to Build (Next Steps)

### Ready Now ✅:

- [x] Poster detection (Moondream)
- [x] Event classification (Moondream)
- [x] Deduplication (SSCD)
- [x] Cropping with padding
- [x] Local storage
- [x] PostgreSQL schema
- [x] Enrichment pipeline

### To Build 🔨:

1. **WhatsApp/Telegram Integration** (2-4 hours)

   - Webhook endpoints
   - Message parsing
   - Response handling

2. **Ingestion API Service** (2 hours)

   - FastAPI endpoints
   - Error handling
   - Rate limiting

3. **Enrichment Worker** (2 hours)

   - Polling logic or trigger mechanism
   - Batch processing
   - Error recovery

4. **Web Frontend** (4-8 hours)

   - Event listing page
   - Poster image serving
   - Filtering and search
   - Responsive design

5. **Railway Deployment Config** (1-2 hours)

   - Volume configuration
   - Environment variables
   - Multi-container setup

6. **Testing & Monitoring** (2-4 hours)
   - End-to-end testing
   - Error tracking
   - Usage monitoring

**Total Effort: ~15-25 hours to production**

## Architecture Benefits

✅ **Colocation**: All data on Railway (volumes + database)
✅ **Separation**: Ingestion, enrichment, display are independent
✅ **Scalability**: Each component can scale independently
✅ **Resilience**: If enrichment fails, ingestion still works
✅ **Cost-Effective**: Railway Volumes cheaper than external storage at your scale
✅ **Simple**: Filesystem-based, no complex cloud integrations

You're absolutely right - Railway Volumes is perfect for this architecture! Everything stays in one ecosystem, costs are minimal, and the colocation benefits are huge.

---

## Implementation Phases to Production

### Phase 1: Core API Service (4-5 hours)

**Goal:** Turn local ingestion code into production API service

**Tasks:**

- Create FastAPI service with `/ingest`, `/health`, `/stats` endpoints
- Wrap existing `PosterIngestionPipeline` in API handlers
- Add request validation and error handling
- Environment configuration

**Files:** `apps/ingestion_api/main.py`, `routes.py`, `models.py`

### Phase 2: Railway Deployment (4-5 hours)

**Goal:** Deploy ingestion API to Railway with volume storage

**Tasks:**

- Create `railway.toml` configuration
- Set up PostgreSQL 17+ database on Railway
- Configure Railway Volume mount at `/app/storage`
- Deploy and test with sample images
- Verify volume persistence

**Deliverable:** Ingestion API running on Railway with persistent storage

### Phase 3: Messaging Integration (5-7 hours)

**Goal:** Users can send posters via WhatsApp/Telegram

**Tasks:**

- **WhatsApp** (3-4 hours):
  - Set up Twilio WhatsApp sandbox
  - Create webhook endpoint
  - Parse incoming messages and download images
  - Send confirmation responses
- **Telegram** (2-3 hours):
  - Create Telegram bot with BotFather
  - Set up python-telegram-bot
  - Handle photo messages
  - Send status updates

**Deliverable:** Users can submit posters and receive confirmations

### Phase 4: Enrichment Worker (4-5 hours)

**Goal:** Automatic background enrichment of pending posters

**Tasks:**

- Create background worker service with polling loop
- Implement SKIP LOCKED query for queue management
- Read cropped posters from Railway Volume
- Run existing enrichment pipeline
- Store results in events table
- Deploy as separate Railway container

**Deliverable:** Auto-enrichment of all submitted posters

### Phase 5: Web Frontend (7-10 hours)

**Goal:** Public website displaying enriched events

**Tasks:**

- Create FastAPI + Jinja2 web service
- Build event listing page with filters
- Add poster image serving from volume
- Create responsive CSS (Berkeley Mono font)
- Add search and filtering
- Deploy to Railway

**Deliverable:** Public-facing website at custom domain

### Phase 6: Container Integration (4-6 hours)

**Goal:** Ensure all 3 containers work together seamlessly

**Tasks:**

- Verify shared volume access across containers
- Configure database connection pooling
- End-to-end integration testing
- Load testing with concurrent users

**Deliverable:** Fully integrated system

### Phase 7: Deployment Automation (4-5 hours)

**Goal:** Repeatable deployment process

**Tasks:**

- Create deployment scripts for each service
- Database migration runner
- Monitoring and alerting setup
- Logging aggregation

### Phase 8: Testing & Validation (5-7 hours)

**Goal:** Ensure system reliability

**Tasks:**

- User acceptance testing with diverse images
- Performance validation (<5 min enrichment)
- Error case testing
- Documentation (user guide, admin guide)

### Phase 9: Launch Preparation (2-3 hours)

**Goal:** Soft launch to friends and family

**Tasks:**

- Create onboarding materials
- Set up usage monitoring
- Share with 5-10 initial users
- Collect feedback and iterate

---

## Total Effort: 39-53 hours

**Timeline Options:**

- **Sprint mode**: 1 week (8 hrs/day)
- **Steady pace**: 2-3 weeks (3-4 hrs/day)
- **Casual**: 4-6 weeks (1-2 hrs/day)

**Minimum Viable Launch:** Phases 1-5 only (28-34 hours)

---

## Recommended Order

**Critical Path:**

```
Phase 1 (API) → Phase 2 (Railway) → Phase 3 (WhatsApp) ✓ Users can submit!
                        ↓
                  Phase 4 (Worker) ✓ Auto-enrichment!
                        ↓
                  Phase 5 (Web) ✓ Public display!
                        ↓
              Phase 6-9 (Polish & Launch)
```

**Week 1 Priority (Quick Win):**

1. Phase 1: API Service (4-5 hours)
2. Phase 2: Railway Deploy (4-5 hours)
3. Phase 3.1: WhatsApp Integration (3 hours)
   - **Result:** Users can submit via WhatsApp!

**Week 2 Priority (Full Pipeline):** 4. Phase 4: Enrichment Worker (4-5 hours) 5. Phase 5: Web Frontend (7-10 hours)

- **Result:** Complete end-to-end system!

---

For detailed task breakdowns, see [`IMPLEMENTATION_PHASES.md`](./IMPLEMENTATION_PHASES.md).

Ready to tackle the next component when you are! 🚀
