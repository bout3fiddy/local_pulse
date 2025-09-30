# Phase 6: Container Integration - Detailed Execution Guide

**Goal:** Ensure all 3 Railway containers work together seamlessly

**Prerequisites:**

- ✅ Phase 5 complete (all 3 services deployed)

**Reference:** [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) - Deployment Architecture section

---

## Step 6.1: Verify Volume Sharing (30 min)

**Test volume access from all containers:**

```bash
# Container 1: Ingestion (WRITE)
railway run --service ingestion ls -la /app/storage/posters/accepted/ | head

# Container 2: Worker (READ)
railway run --service enrichment-worker ls -la /app/storage/posters/accepted/ | head

# Container 3: Web (READ)
railway run --service web-frontend ls -la /app/storage/posters/accepted/ | head
```

**Should show same files in all 3 containers**

**End-to-end volume test:**

```bash
# 1. Upload via ingestion API
curl -X POST https://ingestion-url/api/v1/ingest -F "file=@test.jpg"

# 2. Verify worker can read it
railway logs --service enrichment-worker | grep "Enriching poster"

# 3. Verify web can serve it
curl https://web-url/poster/{poster_id} -I
# Should return 200 OK with image
```

---

## Step 6.2: Configure Database Connection Pooling (45 min)

**From PRODUCTION_ARCHITECTURE.md - recommended pool sizes:**

**File:** `de_onderbuik/core/database.py` (update)

**Add pool configuration:**

```python
# Optimal settings for 3 services sharing one database
POOL_CONFIG = {
    'min_size': 2,    # Minimum connections per service
    'max_size': 10,   # Maximum connections per service
    'max_queries': 50000,
    'max_inactive_connection_lifetime': 300,  # 5 minutes
    'timeout': 60  # Connection timeout
}

async def get_database_pool():
    """Get database connection pool with optimized settings."""
    pool = await asyncpg.create_pool(
        os.getenv('DATABASE_URL'),
        **POOL_CONFIG
    )
    return pool
```

**Monitor connection usage:**

```bash
# Check active connections in database
railway run --service ingestion -- psql -c "
    SELECT
        application_name,
        COUNT(*) as connections
    FROM pg_stat_activity
    WHERE datname = current_database()
    GROUP BY application_name;
"

# Should show ~6-15 total connections (healthy)
# If >25: reduce pool sizes
```

---

## Step 6.3: End-to-End Integration Test (60 min)

**Complete flow test:**

```bash
# Test script
cat > test_e2e.sh << 'EOF'
#!/bin/bash
set -e

echo "🧪 End-to-End Integration Test"
echo "================================"

# 1. Submit via WhatsApp
echo "1. Send poster via WhatsApp (manual step)"
echo "   - Open WhatsApp"
echo "   - Send test poster to bot"
read -p "   Press Enter when sent..."

# 2. Check ingestion
echo "2. Checking ingestion service..."
railway logs --service ingestion --tail 20 | grep "Poster accepted"

# 3. Wait for enrichment (60s max)
echo "3. Waiting for enrichment worker..."
sleep 65

# 4. Check worker processed it
railway logs --service enrichment-worker --tail 20 | grep "Successfully processed"

# 5. Check website displays it
echo "4. Checking website..."
WEB_URL=$(railway domain --service web-frontend)
curl -s $WEB_URL | grep -q "event-card" && echo "✅ Events displayed"

echo ""
echo "✅ END-TO-END TEST PASSED"
EOF

chmod +x test_e2e.sh
./test_e2e.sh
```

---

## Step 6.4: Load Testing (30 min)

**Test concurrent submissions:**

```python
# scripts/load_test.py
import asyncio
import aiohttp
import glob

async def upload_poster(session, url, image_path):
    """Upload one poster."""
    with open(image_path, 'rb') as f:
        data = aiohttp.FormData()
        data.add_field('file', f, filename='poster.jpg')

        async with session.post(f"{url}/api/v1/ingest", data=data) as resp:
            result = await resp.json()
            print(f"✅ {image_path}: {result['accepted']}")

async def load_test(url, num_concurrent=10):
    """Simulate concurrent uploads."""
    images = glob.glob("images/*.jpg")[:num_concurrent]

    async with aiohttp.ClientSession() as session:
        tasks = [upload_poster(session, url, img) for img in images]
        await asyncio.gather(*tasks)

# Run
asyncio.run(load_test("https://your-ingestion-url", num_concurrent=10))
```

**Run load test:**

```bash
poetry run python scripts/load_test.py
```

**Monitor during load test:**

- Railway Metrics → CPU/Memory usage
- Database connections (should stay under 30)
- No errors in logs

---

## Success Criteria

Phase 6 complete when:

✅ All 3 containers access same Railway Volume  
✅ Database connections pooled efficiently (<30 total)  
✅ End-to-end test passes (WhatsApp → Database → Website)  
✅ Load test succeeds (10 concurrent submissions)  
✅ No resource exhaustion (CPU <80%, Memory <80%)  
✅ Services remain healthy under load

**Time:** 4-6 hours

**Reference:** [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) Container Communication section
