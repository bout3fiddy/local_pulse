# Resume GCP Deployment Here

**Last updated:** October 13, 2025

---

## ✅ What's Done

- Cloud SQL: ✅ Running
- Cloud Storage: ✅ Working
- Ingestion API: ✅ Fully operational
- Enrichment Worker: ✅ Deployed (schema fix needed)
- Cloud Tasks: ✅ Instant triggering works
- Security: ✅ All keys in Secret Manager

**Services:**

- Ingestion: https://ingestion-api-940133235587.europe-west1.run.app
- Enrichment: https://enrichment-worker-940133235587.europe-west1.run.app

**Cost:** ~$10/month

---

## ❌ One Issue Remaining

**Enrichment worker fails with:**

```
UndefinedColumnError: column "google_places" of relation "entities" does not exist
```

**Location:** `apps/enrichment_worker/main.py` lines 212-241 in `store_enrichment_result()`

**Fix:** Update INSERT query to match schema from `migrations/001_initial_schema.sql`

---

## 🔧 To Fix and Complete

### Step 1: Update `apps/enrichment_worker/main.py`

Find the `store_enrichment_result()` function (lines 212-241) and change the INSERT query to match the actual schema.

**Current schema (from migration 001):**

```sql
CREATE TABLE entities (
    entity_id UUID,
    poster_id UUID,
    name TEXT,
    entity_type TEXT,
    confidence NUMERIC(3,2),
    insights TEXT,
    is_musical BOOLEAN,
    description TEXT,
    search_query TEXT,
    social_media JSONB,  -- Store all provider data here
    ...
);
```

### Step 2: Test locally

```bash
# Run enrichment worker locally to test database connection
python -m apps.enrichment_worker.api
```

### Step 3: Rebuild and deploy

```bash
# Rebuild for AMD64
docker buildx build --platform linux/amd64 \
  -f deployment/Dockerfile.enrichment \
  -t europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  --push .

# Update service
gcloud run services update enrichment-worker \
  --image=europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  --region=europe-west1 \
  --project=localpulse-469114
```

### Step 4: Test end-to-end

```bash
# Submit a poster
curl -X POST https://ingestion-api-940133235587.europe-west1.run.app/api/v1/ingest \
  -F "file=@images/IMG_8257.jpg" | jq

# Should see:
# - accepted: true
# - poster uploaded to gs://
# - Cloud Task created
# - Enrichment worker processes it
# - Status updated to 'enriched'
```

---

## 📚 Full Documentation

See `deployment/GCP_CURRENT_STATUS.md` for complete details including:

- All connection strings
- Environment variables
- Error details
- Architecture diagram
- Cost breakdown

---

## ⚡ Quick Commands

**Test ingestion:**

```bash
curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health | jq
```

**Check enrichment logs:**

```bash
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=enrichment-worker" \
  --limit=30 --project=localpulse-469114 | grep ERROR
```

**List Cloud Storage files:**

```bash
gsutil ls gs://localpulse-posters/posters/accepted/
```

**Query database:**

```bash
# Connect (5-min IP allowlist)
gcloud sql connect de-onderbuik-db --user=postgres --project=localpulse-469114
# Password: LocalPulse_2025_Secure
# Then: SELECT * FROM posters;
```

---

## 🎯 Success Criteria

When complete:

- [ ] Fix schema mismatch in `store_enrichment_result()`
- [ ] Rebuild enrichment worker
- [ ] Test: Submit poster → Enrichment completes → Data in DB
- [ ] Verify: `SELECT * FROM events` shows enriched data

**Estimated time:** 30-60 minutes

---

**You're 90% there!** Infrastructure is solid, just needs the schema fix.
