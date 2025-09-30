# Phase 2: Railway Deployment - Detailed Execution Guide

**Goal:** Deploy ingestion API to Railway with PostgreSQL and volume storage

**Prerequisites:**

- ✅ Phase 1 complete (API service working locally)
- ✅ Railway account created
- ✅ Railway CLI installed (`npm install -g @railway/cli`)

**Reference:** See [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) - Component 1: Poster Ingestion Service

---

## Step 2.1: Create Railway Project (10 min)

**Login to Railway:**

```bash
cd /Users/swadhinnanda/Projects/git/local_pulse
railway login
```

**Create new project:**

```bash
railway init
# Name: local-pulse-ingestion
```

**Link to project:**

```bash
railway link
```

### Step 2.2: Create railway.toml Configuration (15 min)

**File:** `railway.toml` (at project root)

**Code:**

```toml
# Railway Configuration for Local Pulse Ingestion Service

[build]
builder = "NIXPACKS"
buildCommand = "poetry install --no-dev"

[deploy]
startCommand = "poetry run uvicorn apps.ingestion_api.main:app --host 0.0.0.0 --port $PORT"
healthcheckPath = "/api/v1/health"
healthcheckTimeout = 30
restartPolicyType = "ON_FAILURE"
restartPolicyMaxRetries = 10

# Railway Volume for poster storage
[[deploy.volumes]]
mountPath = "/app/storage"
name = "poster-storage"

[env]
# These will be set in Railway dashboard
# DATABASE_URL = provided by Railway PostgreSQL
# MOONDREAM_API_KEY = set manually
# OPENROUTER_API_KEY = set manually
```

**What to copy:** This entire file, save as-is at project root

### Step 2.3: Add PostgreSQL Database (5 min)

**In Railway dashboard:**

1. Go to your project
2. Click "New" → "Database" → "PostgreSQL"
3. Name it: `local-pulse-db`
4. Select version: **PostgreSQL 17** (or 18 if available)
5. Railway automatically creates `DATABASE_URL` environment variable

**OR via CLI:**

```bash
railway add postgresql
```

**Verify connection:**

```bash
railway run printenv DATABASE_URL
# Should show: postgresql://postgres:password@host:5432/railway
```

### Step 2.4: Run Database Migrations (10 min)

**Connect to Railway database:**

```bash
# Get database URL
export DATABASE_URL=$(railway variables get DATABASE_URL)

# Run migrations
poetry run python -c "
import asyncio
import asyncpg

async def migrate():
    conn = await asyncpg.connect('$DATABASE_URL')

    # Run migrations from migrations/ folder
    with open('migrations/001_initial_schema.sql') as f:
        await conn.execute(f.read())

    with open('migrations/004_add_sscd_embeddings.sql') as f:
        await conn.execute(f.read())

    print('✅ Migrations complete')
    await conn.close()

asyncio.run(migrate())
"
```

**OR use migration script:**

```bash
# Create migration runner
poetry run python scripts/run_migrations.py --database-url $DATABASE_URL
```

**Verify tables exist:**

```bash
railway run -- psql -c "\dt"
# Should show: posters, events, venues, artists tables
```

### Step 2.5: Configure Environment Variables (5 min)

**Set required environment variables in Railway:**

```bash
# Copy from local .env
railway variables set MOONDREAM_API_KEY="$(grep MOONDREAM_API_KEY .env | cut -d '=' -f2 | tr -d '"')"
railway variables set OPENROUTER_API_KEY="$(grep OPENROUTER_API_KEY .env | cut -d '=' -f2 | tr -d '"')"
railway variables set MULTIMODAL_MODEL="google/gemini-2.5-flash-lite"
railway variables set POSTER_STORAGE_DIR="/app/storage/posters"
railway variables set SSCD_THRESHOLD="0.80"
```

**OR set via Railway dashboard:**

1. Go to project → Variables
2. Add each variable manually

**Verify:**

```bash
railway variables
# Should list all variables including DATABASE_URL
```

### Step 2.6: Deploy to Railway (5 min)

**Deploy:**

```bash
railway up
```

**Watch deployment logs:**

```bash
railway logs
```

**Expected output:**

```
Building...
✓ Build completed
Deploying...
✓ Deployment live
Health check passed: /api/v1/health
```

**Get deployment URL:**

```bash
railway domain
# Returns: https://your-service.up.railway.app
```

### Step 2.7: Test Deployed API (10 min)

**Get your deployment URL:**

```bash
export API_URL=$(railway domain)
echo $API_URL
```

**Test health endpoint:**

```bash
curl $API_URL/api/v1/health | jq
```

**Expected response:**

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "database_connected": true,
  "moondream_api_configured": true
}
```

**Test ingestion endpoint:**

```bash
curl -X POST $API_URL/api/v1/ingest \
  -F "file=@images/IMG_8257.jpg" \
  | jq
```

**Expected response:**

```json
{
  "accepted": true,
  "is_event_poster": true,
  "rejection_reason": null,
  "poster_id": "storage/posters/accepted/20250930_...",
  "processing_time": 8.5,
  "classification_confidence": 1.0
}
```

### Step 2.8: Verify Volume Persistence (10 min)

**Test 1: Upload poster and check storage**

```bash
# Upload via API
curl -X POST $API_URL/api/v1/ingest -F "file=@images/IMG_8257.jpg"

# Check if file exists in volume (via Railway shell)
railway run ls /app/storage/posters/accepted/
# Should show the cropped poster file
```

**Test 2: Restart and verify persistence**

```bash
# Restart the service
railway restart

# Wait 30 seconds for restart
sleep 30

# Check files still exist
railway run ls /app/storage/posters/accepted/
# Should show same files (volume persisted)
```

**Test 3: Check database persistence**

```bash
railway run -- psql -c "SELECT COUNT(*) FROM posters;"
# Should show number of ingested posters
```

### Step 2.9: Configure Custom Domain (Optional, 5 min)

**Add custom domain:**

```bash
railway domain add api.localpulse.nl
```

**OR in Railway dashboard:**

1. Go to Settings → Domains
2. Click "Generate Domain" or "Add Custom Domain"
3. Follow DNS configuration instructions

---

## Configuration Files Reference

**From PRODUCTION_ARCHITECTURE.md - Container 1:**

```yaml
# Expected Railway configuration for ingestion service
Service Name: local-pulse-ingestion
Database: PostgreSQL 17+ (shared)
Volume: poster-storage (5GB, mounted at /app/storage)
Environment:
  - DATABASE_URL (auto-set by Railway)
  - MOONDREAM_API_KEY
  - OPENROUTER_API_KEY
  - POSTER_STORAGE_DIR=/app/storage/posters
```

---

## Monitoring Setup (10 min)

**Enable Railway metrics:**

1. Go to project → Metrics
2. Enable CPU, Memory, Network monitoring
3. Set up alerts for:
   - CPU >80%
   - Memory >80%
   - Deployment failures

**View logs:**

```bash
# Real-time logs
railway logs --follow

# Recent logs
railway logs --tail 100
```

**Check resource usage:**

```bash
railway status
```

---

## Testing Checklist

After deployment, verify:

- [ ] ✅ Service is running (green status in Railway dashboard)
- [ ] ✅ Health endpoint returns healthy status
- [ ] ✅ Can upload poster via public URL
- [ ] ✅ Poster is stored in volume (persists after restart)
- [ ] ✅ Database entry created (check via Railway psql)
- [ ] ✅ Environment variables all set correctly
- [ ] ✅ Logs show successful ingestion pipeline execution
- [ ] ✅ Volume usage shows in Railway metrics (<1% for test data)

---

## Troubleshooting

**Issue: Build fails**

```bash
# Check build logs
railway logs --deployment

# Common fixes:
# 1. Missing pyproject.toml → ensure it's committed
# 2. Poetry lock mismatch → run `poetry lock` and commit
# 3. Python version mismatch → check runtime in railway.toml
```

**Issue: Database connection fails**

```bash
# Verify DATABASE_URL is set
railway variables get DATABASE_URL

# Test connection manually
railway run -- psql -c "SELECT version();"
```

**Issue: Volume not mounting**

```bash
# Check volume exists
railway volumes

# Verify mount path in railway.toml
# Restart service after volume changes
railway restart
```

**Issue: Moondream API fails (403/401)**

```bash
# Check API key is set
railway variables get MOONDREAM_API_KEY

# Verify it's not empty/invalid
railway run printenv MOONDREAM_API_KEY
```

---

## Cost Check

After deployment, verify costs in Railway dashboard:

**Expected usage for testing (first week):**

- Service: ~$0.50 (minimal CPU/RAM)
- PostgreSQL: ~$1-2
- Volume: $0.01 (under 1GB)
- **Total: ~$1.50-2.50**

**Set spending limits:**

```bash
# In Railway dashboard → Project → Settings → Usage Limits
# Set monthly limit: $10-20 for safety
```

---

## Success Criteria

Phase 2 is complete when:

✅ Ingestion API deployed and running on Railway  
✅ PostgreSQL 17+ database connected and migrated  
✅ Railway Volume mounted and accessible  
✅ All environment variables configured  
✅ Public URL accessible and health check passing  
✅ Test ingestion successful (poster stored in volume + database)  
✅ Service survives restart (data persists)  
✅ Monitoring and logging working

**Time Spent:** Should be 3-4 hours if following this guide

**Next Step:** Phase 3 - WhatsApp/Telegram Integration

---

## Deliverable

Working production API on Railway with:

- Public HTTPS endpoint: `https://your-service.up.railway.app`
- PostgreSQL database with schema
- 5GB persistent volume for poster storage
- Monitoring and logging configured
- Ready to receive webhooks from messaging platforms
