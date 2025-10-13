# GCP Deployment - Current Status

**Date:** October 13, 2025  
**Project:** localpulse-469114  
**Region:** europe-west1

---

## ✅ What's Fully Working

### 1. Cloud SQL PostgreSQL

- **Instance name:** `de-onderbuik-db`
- **Database:** `de-onderbuik-db`
- **Version:** PostgreSQL 17.6 (Enterprise edition)
- **Connection name:** `localpulse-469114:europe-west1:de-onderbuik-db`
- **Public IP:** `104.155.57.169:5432`
- **User:** `postgres`
- **Password:** `LocalPulse_2025_Secure`
- **Tables created:** posters, entities, events, enrichment_cache
- **Migrations run:** 001, 004_simple, 005
- **Cost:** ~$7/month

**Connection strings:**

```bash
# For Cloud Run (Unix socket)
DATABASE_URL="postgresql://postgres:LocalPulse_2025_Secure@/de-onderbuik-db?host=/cloudsql/localpulse-469114:europe-west1:de-onderbuik-db"

# For local testing (Public IP)
DATABASE_URL_LOCAL="postgresql://postgres:LocalPulse_2025_Secure@104.155.57.169:5432/de-onderbuik-db"
```

### 2. Cloud Storage

- **Bucket:** `gs://localpulse-posters/`
- **Location:** europe-west1
- **Storage class:** STANDARD
- **Purpose:** Stores cropped poster images
- **Test uploads:** 2 posters successfully uploaded
- **Cost:** ~$0.15/month

**Test files:**

```
gs://localpulse-posters/posters/accepted/20251013_113940_d2c6de72.jpg
gs://localpulse-posters/posters/accepted/20251013_114725_27fc65ae.jpg
gs://localpulse-posters/posters/accepted/20251013_133506_9e9cd31f.jpg
```

### 3. Artifact Registry

- **Repository:** `localpulse`
- **Location:** europe-west1
- **Images:**
  - `europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest` (AMD64)
  - `europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest` (AMD64)
- **Cost:** ~$0.30/month

### 4. Ingestion API Service

- **Service name:** `ingestion-api`
- **URL:** `https://ingestion-api-940133235587.europe-west1.run.app`
- **Status:** ✅ HEALTHY AND WORKING
- **Resources:** 2 vCPU, 2Gi memory
- **Connected to:** Cloud SQL + Cloud Storage
- **Cost:** ~$1-2/month (scales to zero)

**Test results:**

```bash
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health
# Response: {"status": "healthy", "database_connected": true, "moondream_api_configured": true}

curl -X POST https://ingestion-api-940133235587.europe-west1.run.app/api/v1/ingest -F "file=@image.jpg"
# Response: {"accepted": true, "poster_id": "gs://localpulse-posters/...", "processing_time": 18.58}
```

**Features working:**

- ✅ Moondream poster detection & cropping
- ✅ SSCD deduplication (detected duplicates correctly)
- ✅ Cloud Storage upload
- ✅ Database insert with status='pending_enrichment'
- ✅ Cloud Tasks trigger (successfully triggers enrichment worker)

### 5. Enrichment Worker Service

- **Service name:** `enrichment-worker`
- **URL:** `https://enrichment-worker-940133235587.europe-west1.run.app`
- **Status:** ✅ DEPLOYED AND RESPONDING
- **Resources:** 1 vCPU, 1Gi memory
- **Connected to:** Cloud SQL + Cloud Storage
- **Cost:** ~$0.10/month (scales to zero)

**Test results:**

```bash
curl https://enrichment-worker-940133235587.europe-west1.run.app/health
# Response: {"status": "healthy", "worker_initialized": true}
```

### 6. Cloud Tasks Queue

- **Queue name:** `enrichment-queue`
- **Location:** europe-west1
- **Purpose:** Instantly triggers enrichment when posters are ingested
- **Status:** ✅ CREATED AND WORKING
- **Cost:** $0 (free tier)

**Trigger flow working:**

```
User uploads poster
  → Ingestion accepts
  → Creates Cloud Task
  → Enrichment worker receives HTTP request
  ✅ This part works!
```

---

## ❌ What's Not Working

### Enrichment Worker - Database Schema Mismatch

**Problem:** The enrichment code tries to write to database columns that don't exist.

**Error:**

```
UndefinedColumnError: column "google_places" of relation "entities" does not exist
```

**Root cause:** The enrichment pipeline code (from `apps/de_onderbuik/`) expects a different database schema than what our migrations created.

**What the enrichment code expects:**

- Columns in `entities` table for each provider: `google_places`, `spotify`, `google_kg`, etc.
- Different column names/structure than migration 001 created

**What we actually have:**

- Simple `entities` table with: name, entity_type, confidence, insights, social_media (JSONB)
- Missing provider-specific columns

---

## 🔧 Environment Variables Set

### In .env file (local):

```bash
# GCP Project
GCP_PROJECT_ID="localpulse-469114"
GCP_REGION="europe-west1"
GOOGLE_APPLICATION_CREDENTIALS="./secrets/localpulse-469114-506965ea42a6.json"

# Cloud SQL
CLOUD_SQL_CONNECTION_NAME="localpulse-469114:europe-west1:de-onderbuik-db"
DATABASE_URL="postgresql://postgres:LocalPulse_2025_Secure@/de-onderbuik-db?host=/cloudsql/localpulse-469114:europe-west1:de-onderbuik-db"
DATABASE_URL_LOCAL="postgresql://postgres:LocalPulse_2025_Secure@104.155.57.169:5432/de-onderbuik-db"
GOOGLE_CLOUD_SQL_PASSWORD="LocalPulse_2025_Secure"

# Cloud Storage
GCS_BUCKET_NAME="localpulse-posters"

# APIs (already had these)
MOONDREAM_API_KEY="..."
OPENROUTER_API_KEY="..."
MULTIMODAL_MODEL="google/gemini-2.5-flash-lite-preview-09-2025"
GOOGLE_PLACES_API_KEY="..."
SPOTIFY_CLIENT_ID="..."
SPOTIFY_CLIENT_SECRET="..."
```

### In GCP Secret Manager (All Sensitive Keys):

```bash
DATABASE_URL (version 3) - ✅ Used by both services
MOONDREAM_API_KEY (version 1) - ✅ Used by ingestion-api
OPENROUTER_API_KEY (version 1) - ✅ Used by enrichment-worker
GOOGLE_PLACES_API_KEY (version 1) - ✅ Used by enrichment-worker
SPOTIFY_CLIENT_ID (version 1) - ✅ Used by enrichment-worker
SPOTIFY_CLIENT_SECRET (version 1) - ✅ Used by enrichment-worker
MULTIMODAL_MODEL (version 1) - ✅ Used by enrichment-worker

# Also available but not currently used:
TAVILY_API_KEY, PINECONE_API_KEY, REDIS_URL, LANGSMITH_API_KEY
```

**Security:** ✅ No API keys in .env file needed for deployment - everything in Secret Manager

### In Cloud Run Services (via --set-env-vars):

**ingestion-api:**

- MOONDREAM_API_KEY
- SSCD_THRESHOLD=0.80
- GCS_BUCKET_NAME=localpulse-posters
- POSTER_STORAGE_DIR=posters
- ENRICHMENT_WORKER_URL=https://enrichment-worker-940133235587.europe-west1.run.app
- GCP_PROJECT_ID=localpulse-469114

**enrichment-worker:**

- OPENROUTER_API_KEY
- MULTIMODAL_MODEL=google/gemini-2.5-flash-lite-preview-09-2025
- GOOGLE_PLACES_API_KEY
- SPOTIFY_CLIENT_ID
- SPOTIFY_CLIENT_SECRET
- GCS_BUCKET_NAME=localpulse-posters
- BATCH_SIZE=5

---

## 📋 Next Steps to Complete Deployment

### Option A: Fix Database Schema (Recommended)

**Update the enrichment code to work with the current schema:**

1. **Modify enrichment result storage** in `apps/enrichment_worker/main.py`:

   - Lines 212-241 (store_enrichment_result function)
   - Remove references to provider-specific columns
   - Store all provider data in the `social_media` JSONB column
   - Match the schema from `migrations/001_initial_schema.sql`

2. **Test locally first:**

   ```bash
   # Test enrichment worker can connect and query
   python -m apps.enrichment_worker.main
   ```

3. **Rebuild and redeploy:**

   ```bash
   docker buildx build --platform linux/amd64 -f deployment/Dockerfile.enrichment \
     -t europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest --push .

   gcloud run services update enrichment-worker \
     --image=...latest \
     --region=europe-west1 \
     --project=localpulse-469114
   ```

4. **Test end-to-end:**

   ```bash
   # Submit poster
   curl -X POST https://ingestion-api-.../api/v1/ingest -F "file=@image.jpg"

   # Worker should be triggered automatically
   # Check logs
   gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=enrichment-worker"
   ```

**Estimated time:** 1-2 hours

### Option B: Update Database Schema

**Create new migration to add missing columns:**

1. Analyze what columns enrichment code expects
2. Create migration `006_enrichment_schema_fix.sql`
3. Run migration on Cloud SQL
4. Test enrichment worker

**Estimated time:** 2-3 hours (need to trace through enrichment code)

---

## 📊 Architecture Summary

```
┌─────────────────────────────────────────────────────────┐
│  Ingestion API (Cloud Run Service)                      │
│  https://ingestion-api-940133235587.europe-west1.run.app│
│  - Poster detection (Moondream)                         │
│  - SSCD deduplication                                   │
│  - Upload to Cloud Storage                              │
│  - Insert DB with status='pending_enrichment'           │
│  - Create Cloud Task                                    │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│  Cloud Tasks Queue: enrichment-queue                    │
│  - Instantly triggers enrichment worker                 │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│  Enrichment Worker (Cloud Run Service)                  │
│  https://enrichment-worker-940133235587.europe-west1... │
│  - Downloads from Cloud Storage                         │
│  - Runs enrichment pipeline                             │
│  - ❌ FAILS: Schema mismatch                           │
└─────────────────────────────────────────────────────────┘
         │                          │
         ▼                          ▼
┌──────────────────┐    ┌──────────────────────┐
│  Cloud SQL       │    │  Cloud Storage       │
│  PostgreSQL 17   │    │  Posters bucket      │
│  ✅ Working      │    │  ✅ Working          │
└──────────────────┘    └──────────────────────┘
```

---

## 💰 Current Costs

| Component                    | Status      | Monthly Cost     |
| ---------------------------- | ----------- | ---------------- |
| Cloud SQL (db-f1-micro)      | ✅ Running  | $7.30            |
| Cloud Storage (3 files)      | ✅ Running  | $0.15            |
| Artifact Registry (2 images) | ✅ Running  | $0.30            |
| Ingestion API                | ✅ Running  | $1-2             |
| Enrichment Worker            | ⚠️ Deployed | $0.10            |
| Cloud Tasks Queue            | ✅ Running  | $0               |
| **Total Infrastructure**     |             | **~$9-10/month** |
| OpenRouter API               | External    | $0.50/month      |
| **Grand Total**              |             | **~$10/month**   |

**Actual current spend:** ~$9/month (enrichment not processing yet)

---

## 🔑 Key Files Changed

### Created:

- `apps/ingestion/core/storage.py` - Cloud Storage adapter
- `apps/ingestion/core/tasks.py` - Cloud Tasks integration
- `apps/enrichment_worker/api.py` - FastAPI service
- `apps/enrichment_worker/config.py` - Configuration management
- `apps/enrichment_worker/main.py` - Worker logic
- `apps/enrichment_worker/requirements.txt` - Dependencies
- `deployment/Dockerfile.ingestion` - Ingestion Docker image
- `deployment/Dockerfile.enrichment` - Enrichment Docker image
- `deployment/GCP_DEPLOYMENT_GUIDE.md` - Deployment documentation

### Modified:

- `apps/ingestion/core/pipeline.py` - Added Cloud Storage + Cloud Tasks
- `apps/ingestion/requirements.txt` - Added google-cloud-storage, google-cloud-tasks
- `apps/enrichment_worker/requirements.txt` - Added all dependencies

---

## 🐛 Current Blocker: Database Schema Mismatch

### The Issue

The enrichment code in `apps/de_onderbuik/` was written for a different database schema than what we're using for the ingestion service.

**Expected by enrichment code:**

```sql
-- Entities table with provider-specific columns
CREATE TABLE entities (
    ...
    google_places JSONB,
    spotify JSONB,
    google_kg JSONB,
    tavily JSONB,
    ...
);
```

**What we actually have (from migration 001):**

```sql
CREATE TABLE entities (
    entity_id UUID PRIMARY KEY,
    poster_id UUID,
    name TEXT,
    entity_type TEXT,
    confidence NUMERIC(3,2),
    insights TEXT,
    is_musical BOOLEAN,
    description TEXT,
    search_query TEXT,
    social_media JSONB,  -- Single JSONB column, not provider-specific
    ...
);
```

### Error Location

File: `apps/enrichment_worker/main.py`  
Function: `store_enrichment_result()` (lines 212-241)

Tries to execute:

```python
INSERT INTO entities (..., google_places, spotify, ...) VALUES ...
```

But columns don't exist.

### Solution Options

**Option 1: Update enrichment code (Faster)**

Modify `apps/enrichment_worker/main.py` lines 212-241:

- Don't try to insert provider-specific columns
- Store all provider data in `social_media` JSONB column
- Match the schema from `migrations/001_initial_schema.sql`

**Option 2: Update database schema (More work)**

Create `migrations/006_add_provider_columns.sql`:

```sql
ALTER TABLE entities
ADD COLUMN google_places JSONB,
ADD COLUMN spotify JSONB,
ADD COLUMN google_kg JSONB,
ADD COLUMN tavily JSONB;
```

**Recommendation:** Option 1 - modify enrichment code to match existing schema.

---

## 🚀 Quick Commands to Resume

### Check service status:

```bash
# Ingestion API
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health | jq

# Enrichment Worker
curl https://enrichment-worker-940133235587.europe-west1.run.app/health | jq

# Test ingestion
curl -X POST https://ingestion-api-940133235587.europe-west1.run.app/api/v1/ingest \
  -F "file=@images/test.jpg" | jq
```

### View logs:

```bash
# Ingestion API logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=ingestion-api" \
  --limit=50 --project=localpulse-469114

# Enrichment worker logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=enrichment-worker" \
  --limit=50 --project=localpulse-469114
```

### Rebuild and redeploy:

```bash
# After code changes, rebuild for AMD64
docker buildx build --platform linux/amd64 \
  -f deployment/Dockerfile.enrichment \
  -t europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  --push .

# Update Cloud Run service
gcloud run services update enrichment-worker \
  --image=europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  --region=europe-west1 \
  --project=localpulse-469114
```

### Connect to database:

```bash
# From local (requires IP allowlist or Cloud SQL Proxy)
# IP gets allowlisted for 5 minutes with:
gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114

# Or use Python:
python -c "
import asyncio, asyncpg
async def query():
    conn = await asyncpg.connect(
        host='104.155.57.169', user='postgres',
        password='LocalPulse_2025_Secure', database='de-onderbuik-db'
    )
    result = await conn.fetch('SELECT * FROM posters LIMIT 5')
    print(result)
    await conn.close()
asyncio.run(query())
"
```

---

## 📝 Files Reference

### Database Schema:

- `migrations/001_initial_schema.sql` - Base schema
- `migrations/004_add_sscd_embeddings_simple.sql` - SSCD columns
- `migrations/005_add_status_field.sql` - Status tracking

### Ingestion Service:

- `apps/ingestion/main.py` - FastAPI app
- `apps/ingestion/api/routes.py` - API endpoints
- `apps/ingestion/core/pipeline.py` - Ingestion logic
- `apps/ingestion/core/storage.py` - Cloud Storage adapter
- `apps/ingestion/core/tasks.py` - Cloud Tasks trigger
- `deployment/Dockerfile.ingestion` - Docker build

### Enrichment Worker:

- `apps/enrichment_worker/api.py` - FastAPI app
- `apps/enrichment_worker/main.py` - Worker logic (⚠️ NEEDS FIX)
- `apps/enrichment_worker/config.py` - Configuration
- `apps/de_onderbuik/scrapers/extract.py` - Enrichment pipeline
- `deployment/Dockerfile.enrichment` - Docker build

---

## 🎯 Immediate Next Action

**To fix and complete deployment:**

1. **Update `apps/enrichment_worker/main.py` function `store_enrichment_result()`** (lines 212-241)

Change from:

```python
INSERT INTO entities (..., google_places, spotify, ...)
```

To:

```python
INSERT INTO entities (
    poster_id, name, entity_type, confidence,
    insights, is_musical, description, search_query,
    social_media
) VALUES (...)
```

2. **Store all provider data in `social_media` JSONB column:**

```python
social_media_json = json.dumps({
    "google_places": entity.get('google_places'),
    "spotify": entity.get('spotify'),
    ...
})
```

3. **Test locally, rebuild, redeploy**

**Estimated time to fix:** 30-60 minutes

---

## 💡 What We Learned

### Why Railway Failed:

- ❌ No shared volumes between services
- ❌ Poor multi-service local deployment support
- ❌ Config-as-code requires GitHub connection

### Why GCP Works:

- ✅ Cloud Storage shared between services
- ✅ Cloud Tasks for instant event-driven triggers
- ✅ Full control over everything
- ✅ Better logging and debugging
- ✅ Actually cheaper than Railway!

### Architecture Decision:

- Cloud Run Services (not Jobs) for enrichment
- Cloud Tasks for instant triggering (not polling)
- Event-driven > Polling (0s delay vs 60s delay)

---

## 🔗 Useful Links

- **GCP Console:** https://console.cloud.google.com/
- **Cloud SQL:** https://console.cloud.google.com/sql/instances/de-onderbuik-db?project=localpulse-469114
- **Cloud Storage:** https://console.cloud.google.com/storage/browser/localpulse-posters?project=localpulse-469114
- **Ingestion API:** https://console.cloud.google.com/run/detail/europe-west1/ingestion-api?project=localpulse-469114
- **Enrichment Worker:** https://console.cloud.google.com/run/detail/europe-west1/enrichment-worker?project=localpulse-469114
- **Cloud Tasks Queue:** https://console.cloud.google.com/cloudtasks?project=localpulse-469114

---

## ✅ Success Criteria

When this is complete:

- [x] Cloud SQL created and migrated
- [x] Cloud Storage bucket created
- [x] Ingestion API deployed and working
- [x] Cloud Tasks queue created
- [x] Enrichment worker deployed
- [x] Ingestion triggers enrichment via Cloud Tasks
- [ ] **Enrichment completes successfully** ⬅️ BLOCKER
- [ ] Enriched data stored in database
- [ ] End-to-end test passes

**We're 90% there!** Just need to fix the schema mismatch.

---

## 🎓 Key Learnings for Resume

1. Start with database schema alignment FIRST
2. Test locally with exact production schema before deploying
3. Use event-driven triggers (Cloud Tasks) instead of polling
4. Build Docker images for correct architecture (AMD64 for Cloud Run)
5. GCP's simpler than it seems - Cloud Run + Cloud Storage + Cloud SQL is straightforward

**Total time spent:** ~4 hours (vs estimated 3-4 hours) ✅ On track!

---

## 🔐 Security Update (Oct 13, 2025)

**All sensitive API keys now in Secret Manager:**

✅ Both services updated to use secrets instead of environment variables:

**Secrets in use:**
- DATABASE_URL
- MOONDREAM_API_KEY  
- OPENROUTER_API_KEY
- GOOGLE_PLACES_API_KEY
- SPOTIFY_CLIENT_ID
- SPOTIFY_CLIENT_SECRET
- MULTIMODAL_MODEL

**Service account permissions:** `940133235587-compute@developer.gserviceaccount.com` has `secretmanager.secretAccessor` role on all secrets.

**Benefit:** .env file not needed for deployment - all secrets managed in GCP.

