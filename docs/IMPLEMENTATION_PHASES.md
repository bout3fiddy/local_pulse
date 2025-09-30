# Implementation Phases - Path to Production

Complete breakdown of remaining work to launch Local Pulse to friends and family.

## Current State ✅

**Completed Components:**

- ✅ Poster detection with Moondream (detects "event poster with date")
- ✅ Cropping with 3% padding (removes edge artifacts)
- ✅ Event classification (95% accuracy)
- ✅ SSCD deduplication (100% F1 score)
- ✅ PostgreSQL schema and local storage
- ✅ Enrichment pipeline (vision + entity extraction + API lookups)

**What Works Locally:**

- Complete ingestion pipeline (detect → crop → classify → deduplicate → store)
- Enrichment pipeline (vision analysis → venue/artist lookup → data enrichment)
- All processing tested and validated

---

## Phase 1: Core API Service (Foundation)

**Goal:** Turn local ingestion code into a production API service

**Tasks:**

### 1.1 Create Ingestion API Service (3-4 hours)

- [ ] Create `apps/ingestion_api/main.py` with FastAPI app
- [ ] Add `POST /ingest` endpoint (accepts image upload or URL)
- [ ] Add `GET /ingest/status/{job_id}` endpoint (check processing status)
- [ ] Add `GET /health` endpoint (health check)
- [ ] Add `GET /stats` endpoint (ingestion statistics)
- [ ] Wrap existing `PosterIngestionPipeline` in API handlers
- [ ] Add request validation (file size, format, rate limiting)
- [ ] Add response models (success/error with proper status codes)

**Files to Create:**

```
apps/
  ingestion_api/
    __init__.py
    main.py              # FastAPI app
    routes.py            # API endpoints
    models.py            # Request/response models
    dependencies.py      # DB pool, services
```

**Example Endpoint:**

```python
@app.post("/ingest")
async def ingest_poster(
    file: UploadFile = File(...),
    db_pool: Pool = Depends(get_db_pool)
):
    # Save temp file
    temp_path = save_upload(file)

    # Run ingestion pipeline
    pipeline = PosterIngestionPipeline(db_pool)
    result = await pipeline.ingest(temp_path)

    # Return result
    return {
        "accepted": result.accepted,
        "reason": result.rejection_reason,
        "poster_id": result.stored_path
    }
```

### 1.2 Add Error Handling & Logging (1 hour)

- [ ] Structured error responses
- [ ] Request/response logging
- [ ] Error tracking (Sentry optional)
- [ ] Timeout handling for Moondream API

### 1.3 Environment Configuration (30 min)

- [ ] Create `.env.production` template
- [ ] Document all required environment variables
- [ ] Add config validation on startup

**Deliverable:** Working API service that accepts images and runs ingestion pipeline

---

## Phase 2: Railway Deployment (Infrastructure)

**Goal:** Deploy ingestion API to Railway with volume storage

**Dependencies:** Phase 1 complete

**Tasks:**

### 2.1 Railway Configuration (2 hours)

- [ ] Create `railway.toml` for ingestion service
- [ ] Configure Railway Volume mount (`/app/storage`)
- [ ] Set up PostgreSQL 17+ database on Railway
- [ ] Configure environment variables in Railway dashboard
- [ ] Set up health check endpoints

**railway.toml:**

```toml
[build]
builder = "NIXPACKS"

[deploy]
startCommand = "uvicorn apps.ingestion_api.main:app --host 0.0.0.0 --port $PORT"
healthcheckPath = "/health"
healthcheckTimeout = 30
restartPolicyType = "ON_FAILURE"

[[volumes]]
mountPath = "/app/storage"
name = "poster-storage"

[env]
DATABASE_URL = "${{Postgres.DATABASE_URL}}"
MOONDREAM_API_KEY = "${{MOONDREAM_API_KEY}}"
```

### 2.2 Database Migration (1 hour)

- [ ] Run migrations on Railway PostgreSQL
- [ ] Verify PostgreSQL version is 17+
- [ ] Test database connection from Railway
- [ ] Set up connection pooling

### 2.3 Test Deployment (1 hour)

- [ ] Deploy to Railway
- [ ] Test `/health` endpoint
- [ ] Test `/ingest` with sample image
- [ ] Verify volume persistence (upload → restart → check file still exists)
- [ ] Check logs and monitoring

**Deliverable:** Ingestion API running on Railway with persistent storage

---

## Phase 3: Messaging Integration (User Input)

**Goal:** Users can send posters via WhatsApp or Telegram

**Dependencies:** Phase 2 complete (need deployed API)

**Tasks:**

### 3.1 WhatsApp Integration (3-4 hours)

- [ ] Set up Twilio WhatsApp sandbox (or Business API)
- [ ] Create webhook endpoint `POST /webhook/whatsapp`
- [ ] Parse incoming messages (extract image URL)
- [ ] Download image from Twilio URL
- [ ] Call ingestion API with image
- [ ] Send response message to user
  - ✅ "Poster accepted! Processing..."
  - ❌ "Rejected: [reason]"

**Implementation:**

```python
@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    data = await request.form()

    # Extract image
    if data.get('MediaUrl0'):
        image_url = data['MediaUrl0']
        from_number = data['From']

        # Download and ingest
        result = await ingest_from_url(image_url)

        # Send response
        if result.accepted:
            await send_whatsapp(from_number, "✅ Event poster accepted!")
        else:
            await send_whatsapp(from_number, f"❌ {result.rejection_reason}")
```

### 3.2 Telegram Integration (2-3 hours)

- [ ] Create Telegram bot (BotFather)
- [ ] Set up python-telegram-bot
- [ ] Add photo message handler
- [ ] Download photo from Telegram servers
- [ ] Call ingestion API
- [ ] Send status message to user

**Implementation:**

```python
from telegram import Update
from telegram.ext import Application, MessageHandler, filters

async def handle_photo(update: Update, context):
    # Download photo
    photo_file = await update.message.photo[-1].get_file()
    photo_path = await photo_file.download_to_drive()

    # Ingest
    result = await ingestion_pipeline.ingest(photo_path)

    # Respond
    if result.accepted:
        await update.message.reply_text("✅ Event poster accepted!")
    else:
        await update.message.reply_text(f"❌ {result.rejection_reason}")
```

### 3.3 Integration Testing (1-2 hours)

- [ ] Test WhatsApp end-to-end (send image → receive confirmation)
- [ ] Test Telegram end-to-end
- [ ] Test error cases (non-images, corrupted files, etc.)
- [ ] Test concurrent submissions from multiple users

**Deliverable:** Users can submit posters via WhatsApp and Telegram

---

## Phase 4: Enrichment Worker (Background Processing)

**Goal:** Automatically enrich pending posters in background

**Dependencies:** Phase 2 complete (need database and volume access)

**Tasks:**

### 4.1 Create Enrichment Worker Service (3-4 hours)

- [ ] Create `apps/enrichment_worker/main.py`
- [ ] Implement polling loop (check for pending_enrichment)
- [ ] Read cropped posters from Railway Volume
- [ ] Run existing enrichment pipeline
- [ ] Store results in events table
- [ ] Update poster status to 'enriched'
- [ ] Add error handling and retry logic

**Worker Structure:**

```python
async def enrichment_worker():
    """Background worker for enriching pending posters."""
    while True:
        # Poll for pending posters with SKIP LOCKED
        pending = await db.fetch("""
            SELECT poster_id, file_path
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY created_at ASC
            LIMIT 10
            FOR UPDATE SKIP LOCKED
        """)

        for poster in pending:
            try:
                # Read from volume
                image_path = f"/app/storage/{poster['file_path']}"

                # Enrich
                enriched = await enrich_poster(image_path)

                # Store
                await store_enriched_event(poster['poster_id'], enriched)

                # Mark complete
                await db.execute("""
                    UPDATE posters
                    SET status = 'enriched'
                    WHERE poster_id = $1
                """, poster['poster_id'])

            except Exception as e:
                logger.error(f"Enrichment failed for {poster['poster_id']}: {e}")
                await db.execute("""
                    UPDATE posters
                    SET status = 'enrichment_failed', error_message = $2
                    WHERE poster_id = $1
                """, poster['poster_id'], str(e))

        # Wait before next poll
        await asyncio.sleep(60)  # 1 minute
```

### 4.2 Deploy Enrichment Worker to Railway (1-2 hours)

- [ ] Create separate Railway service for worker
- [ ] Mount same volume as ingestion service
- [ ] Connect to same PostgreSQL database
- [ ] Configure environment variables
- [ ] Deploy and verify polling starts

**railway.toml (worker):**

```toml
[build]
builder = "NIXPACKS"

[deploy]
startCommand = "python -m apps.enrichment_worker.main"
restartPolicyType = "ALWAYS"

[[volumes]]
mountPath = "/app/storage"
name = "poster-storage"  # SAME volume as ingestion
```

### 4.3 Monitoring & Observability (1 hour)

- [ ] Add worker health check (last successful poll timestamp)
- [ ] Log enrichment success/failure rates
- [ ] Track processing queue length
- [ ] Alert if queue backs up (>100 pending)

**Deliverable:** Automatic background enrichment of accepted posters

---

## Phase 5: Web Frontend (Public Display)

**Goal:** Beautiful website showing enriched events to public

**Dependencies:** Phase 4 complete (need enriched data)

**Tasks:**

### 5.1 Create Web Frontend Service (4-6 hours)

- [ ] Create `apps/web_frontend/main.py` with FastAPI
- [ ] Add homepage route `GET /` (list upcoming events)
- [ ] Add event detail route `GET /event/{event_id}`
- [ ] Add poster image serving `GET /poster/{poster_id}`
- [ ] Add filter/search routes
- [ ] Create Jinja2 templates (HTML)
- [ ] Add CSS styling (Berkeley Mono font, clean design)

**Routes:**

```python
@app.get("/")
async def home(
    date_from: Optional[date] = None,
    venue: Optional[str] = None,
    search: Optional[str] = None
):
    """Homepage with event listings."""
    query = """
        SELECT e.*, p.file_path as poster_path
        FROM events e
        JOIN posters p ON e.poster_id = p.poster_id
        WHERE e.event_date >= COALESCE($1, CURRENT_DATE)
    """

    events = await db.fetch(query, date_from)
    return templates.TemplateResponse("home.html", {
        "events": events,
        "filters": {"date_from": date_from, "venue": venue}
    })

@app.get("/poster/{poster_id}")
async def serve_poster(poster_id: str):
    """Serve poster image from Railway Volume."""
    poster = await db.fetchrow(
        "SELECT file_path FROM posters WHERE poster_id = $1",
        poster_id
    )

    image_path = f"/app/storage/{poster['file_path']}"
    return FileResponse(image_path)
```

### 5.2 Design Frontend UI (3-4 hours)

- [ ] Create `templates/home.html` (event listing)
- [ ] Create `templates/event_detail.html` (single event view)
- [ ] Create `static/styles.css` (styling with Berkeley Mono)
- [ ] Make responsive (mobile-friendly)
- [ ] Add filters (date, venue, genre)
- [ ] Add search functionality
- [ ] Add map view (optional, using venue coordinates)

**Homepage Layout:**

```html
┌──────────────────────────────────────────────────────┐ │ 🎵 Local Pulse
Utrecht [Search 🔍]│ ├──────────────────────────────────────────────────────┤ │
Filters: [All Dates ▼] [All Venues ▼] [All Genres ▼]│
├──────────────────────────────────────────────────────┤ │ │ │
┌─────────────────────────────────────────────────┐│ │ │ [Poster] │ LOOSE ENDS +
Guests ││ │ │ Image │ Saturday, Oct 23 • 20:00 ││ │ │ │ 📍 BETON-T, Utrecht ││ │
│ │ 🎸 The Bug Club, Bowl, Crows... ││ │ │ │ [View Details →] ││ │
└─────────────────────────────────────────────────┘│ │ │ │
┌─────────────────────────────────────────────────┐│ │ │ [Poster] │ DJ Night at
Kabul ││ │ │ Image │ Friday, Oct 15 • 22:00 ││ │ │ │ 📍 KABUL à GoGo ││ │
└─────────────────────────────────────────────────┘│ │ │ │ [Load More Events...]
│ └──────────────────────────────────────────────────────┘
```

### 5.3 Deploy Web Frontend (1 hour)

- [ ] Create Railway service for web frontend
- [ ] Mount same volume (read-only for serving images)
- [ ] Connect to PostgreSQL
- [ ] Configure public domain/URL
- [ ] Deploy and test

**Deliverable:** Public website displaying enriched events

---

## Phase 6: Container Communication & Orchestration

**Goal:** Ensure all 3 containers work together smoothly

**Dependencies:** Phases 1-5 deployed individually

**Tasks:**

### 6.1 Shared Volume Configuration (1 hour)

- [ ] Verify all 3 containers mount same Railway Volume
- [ ] Test: Ingestion writes → Worker reads → Web serves
- [ ] Set proper file permissions
- [ ] Add volume size monitoring

**Volume Access Pattern:**

```
Railway Volume: poster-storage (5GB)
├─ Ingestion Service: READ + WRITE (storage/posters/accepted/)
├─ Enrichment Worker: READ (storage/posters/accepted/)
└─ Web Frontend: READ (storage/posters/accepted/)
```

### 6.2 Database Connection Sharing (1 hour)

- [ ] Configure connection pooling (max connections per service)
- [ ] Test concurrent access from all 3 services
- [ ] Monitor connection usage
- [ ] Optimize pool sizes

**Connection Pool Config:**

```python
# Each service
DATABASE_POOL_MIN = 2
DATABASE_POOL_MAX = 10

# Total max: 3 services × 10 = 30 connections
# Railway PostgreSQL supports 100+ connections
```

### 6.3 Inter-Service Communication (Optional, 1-2 hours)

- [ ] Add PostgreSQL NOTIFY/LISTEN for real-time updates
  - Ingestion → NOTIFY 'new_poster' → Worker wakes up immediately
  - Worker → NOTIFY 'new_event' → Web can update without polling
- [ ] OR stick with polling (simpler, 1-minute lag acceptable)

**Recommendation:** Start without NOTIFY, add later if needed.

### 6.4 Integration Testing (2-3 hours)

- [ ] End-to-end test: WhatsApp → Ingestion → Worker → Web display
- [ ] Test concurrent users submitting posters
- [ ] Test worker handling multiple pending posters
- [ ] Test web serving while ingestion/enrichment running
- [ ] Load testing (simulate 50+ submissions)

**Deliverable:** All 3 containers working together seamlessly

---

## Phase 7: Deployment Scripts & Automation

**Goal:** Make deployment repeatable and reliable

**Tasks:**

### 7.1 Create Deployment Scripts (2 hours)

- [ ] `scripts/deploy_ingestion.sh` - Deploy ingestion service
- [ ] `scripts/deploy_worker.sh` - Deploy enrichment worker
- [ ] `scripts/deploy_web.sh` - Deploy web frontend
- [ ] `scripts/deploy_all.sh` - Deploy entire stack
- [ ] Add rollback scripts (if deployment fails)

### 7.2 Database Migration Scripts (1 hour)

- [ ] Create migration runner for Railway
- [ ] Version migrations (001_initial.sql, 002_add_events.sql, etc.)
- [ ] Add `scripts/migrate_railway.sh`
- [ ] Test migration on clean database

### 7.3 Monitoring & Alerts (1-2 hours)

- [ ] Set up Railway logs aggregation
- [ ] Add uptime monitoring (UptimeRobot or similar)
- [ ] Configure alerts for:
  - API downtime
  - Worker stopped processing
  - Queue backing up (>50 pending posters)
  - Volume storage >80% full
- [ ] Dashboard for key metrics (optional: Grafana)

**Deliverable:** Reliable, repeatable deployment process

---

## Phase 8: Testing & Validation

**Goal:** Ensure system works reliably for friends and family

**Tasks:**

### 8.1 User Acceptance Testing (2-3 hours)

- [ ] Test with 5-10 diverse poster images
- [ ] Test error cases:
  - Non-poster images
  - Corrupted files
  - Duplicate submissions
  - Advertisement posters
- [ ] Test messaging bot responses
- [ ] Test website on mobile devices
- [ ] Get feedback from 2-3 test users

### 8.2 Performance Validation (1 hour)

- [ ] Measure end-to-end latency (WhatsApp → Website)
  - Target: <5 minutes for enrichment
- [ ] Test concurrent load (10 users submitting simultaneously)
- [ ] Verify rate limits don't break (Moondream 5000/day)
- [ ] Check costs (Moondream, OpenRouter, Railway)

### 8.3 Documentation (2 hours)

- [ ] User guide (how to submit posters via WhatsApp/Telegram)
- [ ] Admin guide (monitoring, troubleshooting)
- [ ] Update README with deployment instructions
- [ ] Document known issues and limitations

**Deliverable:** Validated system ready for real users

---

## Phase 9: Launch Preparation

**Goal:** Soft launch to friends and family

**Tasks:**

### 9.1 Create Onboarding (1 hour)

- [ ] Welcome message for new users
- [ ] Example poster submission instructions
- [ ] Link to website
- [ ] Feedback collection mechanism

### 9.2 Monitoring Setup (1 hour)

- [ ] Set up error tracking
- [ ] Monitor usage patterns
- [ ] Track acceptance/rejection rates
- [ ] Monitor API costs

### 9.3 Soft Launch (Ongoing)

- [ ] Share with 5-10 friends/family
- [ ] Collect feedback
- [ ] Fix urgent bugs
- [ ] Iterate on UX

**Deliverable:** Live system with real users!

---

## Task Summary by Phase

| Phase       | Focus                 | Est. Time       | Complexity  |
| ----------- | --------------------- | --------------- | ----------- |
| **Phase 1** | API Service           | 4-5 hours       | Medium      |
| **Phase 2** | Railway Deploy        | 4-5 hours       | Medium      |
| **Phase 3** | WhatsApp/Telegram     | 5-7 hours       | Low-Medium  |
| **Phase 4** | Enrichment Worker     | 4-5 hours       | Medium      |
| **Phase 5** | Web Frontend          | 7-10 hours      | Medium-High |
| **Phase 6** | Container Integration | 4-6 hours       | Medium      |
| **Phase 7** | Deploy Scripts        | 4-5 hours       | Low-Medium  |
| **Phase 8** | Testing               | 5-7 hours       | Medium      |
| **Phase 9** | Launch Prep           | 2-3 hours       | Low         |
| **TOTAL**   |                       | **39-53 hours** |             |

**Realistic Timeline:**

- **Focused work**: 1 week (8 hours/day)
- **Part-time**: 2-3 weeks (3-4 hours/day)
- **Casual pace**: 4-6 weeks (1-2 hours/day)

---

## Critical Path (Must Do in Order)

```
Phase 1 → Phase 2 → Phase 3
         ↓
       Phase 4 (can be parallel with Phase 3)
         ↓
       Phase 5
         ↓
       Phase 6
         ↓
       Phase 7 → Phase 8 → Phase 9
```

**Fastest Path to Working System:**

1. Phase 1 + 2 (API + Railway) - 8-10 hours
2. Phase 3 (WhatsApp) - 3-4 hours → **Can submit posters!**
3. Phase 4 (Worker) - 4-5 hours → **Auto-enrichment!**
4. Phase 5 (Web) - 7-10 hours → **Public website!**
5. Phase 6-9 (Polish) - 15-20 hours → **Production ready!**

**Minimum Viable Launch:** Complete Phases 1-5 (28-34 hours)

---

## What You Can Parallelize

If working with a team or in stages:

**Can Work Simultaneously:**

- Phase 3 (WhatsApp/Telegram) + Phase 4 (Worker) - both need Phase 2 done first
- Phase 5 (Web Frontend) can start once database schema is final
- Phase 7 (Scripts) can be written alongside other phases

**Must Be Sequential:**

- Phase 1 before Phase 2 (need API code to deploy)
- Phase 2 before Phase 3/4 (need deployed infrastructure)
- Phase 4 before Phase 8 (need enrichment working to test)

---

## Quick Wins (Do These First)

**Week 1 Priority:**

1. ✅ Phase 1: API Service (4-5 hours) - Foundation
2. ✅ Phase 2: Railway Deploy (4-5 hours) - Infrastructure
3. ✅ Phase 3.1: WhatsApp Integration (3 hours) - User input working!

**At this point:** Users can submit posters via WhatsApp and get confirmations!

**Week 2 Priority:** 4. ✅ Phase 4: Enrichment Worker (4-5 hours) - Automated processing 5. ✅ Phase 5: Basic Web Frontend (7-10 hours) - Public display

**At this point:** Full end-to-end system working!

---

## Risk Mitigation

**Potential Blockers:**

1. **Railway Volume Sharing Between Containers**

   - Risk: Volume mount issues across services
   - Mitigation: Test volume sharing early in Phase 2
   - Backup: Use GCS if volumes don't work

2. **Moondream API Rate Limits**

   - Risk: Hit 5000/day limit with too many submissions
   - Mitigation: Track usage, add queue if needed
   - Backup: Cache detection results, batch processing

3. **PostgreSQL Connection Exhaustion**

   - Risk: 3 services × 10 connections = potential exhaustion
   - Mitigation: Proper connection pooling, monitoring
   - Backup: Reduce pool sizes, use pgBouncer

4. **Enrichment Pipeline Failures**
   - Risk: External API failures (Google Places, OpenRouter)
   - Mitigation: Retry logic, error status tracking
   - Backup: Manual review queue for failed enrichments

---

## What's NOT Included (Future Enhancements)

These are nice-to-haves, not required for launch:

- ❌ User authentication (everyone can submit for now)
- ❌ Admin dashboard (use database directly)
- ❌ Analytics/metrics dashboard
- ❌ Email notifications
- ❌ Social media sharing features
- ❌ Calendar integration (iCal export)
- ❌ Mobile app (website is mobile-friendly enough)
- ❌ Advanced search (full-text, semantic)

**Focus on MVP:** WhatsApp → Process → Display

---

## Next Session Planning

**When you're ready to start Phase 1, we'll:**

1. Create `apps/ingestion_api/` structure
2. Build FastAPI endpoints wrapping your existing pipeline
3. Add error handling and validation
4. Test locally before deploying

**Estimated session time:** 2-3 hours to complete Phase 1

Ready to start when you are! 🚀
