# Phases 7-9: Deployment, Testing, and Launch

**Combined guide for operational phases**

**Reference:** [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) and [IMPLEMENTATION_PHASES.md](../IMPLEMENTATION_PHASES.md)

---

## Phase 7: Deployment Automation (4-5 hours)

**Goal:** Repeatable, reliable deployment process

### 7.1: Create Deployment Scripts (2 hours)

**File:** `scripts/deploy_all.sh`

```bash
#!/bin/bash
# Deploy all services to Railway

set -e

echo "🚀 Deploying Local Pulse to Railway"
echo "===================================="

# Deploy ingestion service
echo "1. Deploying ingestion service..."
railway up --service ingestion

# Deploy worker
echo "2. Deploying enrichment worker..."
railway up --service enrichment-worker

# Deploy web frontend
echo "3. Deploying web frontend..."
railway up --service web-frontend

echo ""
echo "✅ All services deployed"
echo ""
echo "URLs:"
echo "  Ingestion API: $(railway domain --service ingestion)"
echo "  Web Frontend:  $(railway domain --service web-frontend)"
```

**Individual deployment scripts:**

- `scripts/deploy_ingestion.sh`
- `scripts/deploy_worker.sh`
- `scripts/deploy_web.sh`

**Database migration script:**

**File:** `scripts/migrate_railway.sh`

```bash
#!/bin/bash
# Run database migrations on Railway PostgreSQL

railway run -- psql << EOF
\i migrations/001_initial_schema.sql
\i migrations/004_add_sscd_embeddings.sql
EOF

echo "✅ Migrations complete"
```

### 7.2: Monitoring Setup (2 hours)

**Add health check endpoint for each service:**

```python
# Health check that verifies all dependencies
@app.get("/health/detailed")
async def detailed_health():
    return {
        "database": await check_db(),
        "volume": check_volume_accessible(),
        "moondream_api": check_moondream_key(),
        "last_successful_process": get_last_success_time()
    }
```

**Set up UptimeRobot:**

1. Go to https://uptimerobot.com
2. Add monitors for:
   - Ingestion API health endpoint
   - Web frontend homepage
   - Worker health (via custom endpoint)
3. Configure alerts (email/SMS)

**Railway monitoring:**

- Enable metrics in Railway dashboard
- Set up alerts for:
  - Service down >5 minutes
  - CPU >80% for >10 minutes
  - Memory >80%
  - Deployment failures

### 7.3: Logging Aggregation (1 hour)

**Centralized logging query:**

```bash
# View logs from all services
railway logs --service ingestion --tail 50
railway logs --service enrichment-worker --tail 50
railway logs --service web-frontend --tail 50
```

**Create log analysis script:**

**File:** `scripts/analyze_logs.sh`

```bash
#!/bin/bash
# Analyze Railway logs for errors and patterns

echo "📊 Log Analysis"
echo "==============="

echo "Ingestion errors (last 24h):"
railway logs --service ingestion --tail 1000 | grep "ERROR" | wc -l

echo "Worker processed (last 24h):"
railway logs --service enrichment-worker --tail 1000 | grep "Successfully processed" | wc -l

echo "Failed enrichments:"
railway logs --service enrichment-worker --tail 1000 | grep "Failed to process" | wc -l
```

---

## Phase 8: Testing & Validation (5-7 hours)

**Goal:** Ensure system reliability before user launch

### 8.1: Test Scenarios (3 hours)

**Create test suite:**

**File:** `tests/integration/test_e2e_production.py`

```python
"""
End-to-End Production Tests

Tests complete flow through production Railway deployment.
"""

import asyncio
import pytest
from pathlib import Path


@pytest.mark.integration
async def test_event_poster_accepted():
    """Test that valid event poster is accepted and enriched."""
    # Upload poster
    result = await upload_to_api("images/IMG_8257.jpg")
    assert result['accepted'] == True

    # Wait for enrichment
    await asyncio.sleep(120)

    # Check appears on website
    events = await fetch_website_events()
    assert len(events) > 0


@pytest.mark.integration
async def test_non_event_poster_rejected():
    """Test that advertisement is rejected."""
    result = await upload_to_api("images/advertisement.jpg")
    assert result['accepted'] == False
    assert 'non-event' in result['rejection_reason'].lower()


@pytest.mark.integration
async def test_duplicate_poster_rejected():
    """Test duplicate detection works."""
    # Upload same poster twice
    result1 = await upload_to_api("images/test.jpg")
    result2 = await upload_to_api("images/test.jpg")

    assert result1['accepted'] == True
    assert result2['accepted'] == False
    assert 'duplicate' in result2['rejection_reason'].lower()
```

**Run integration tests:**

```bash
poetry run pytest tests/integration/test_e2e_production.py -v
```

### 8.2: Performance Validation (2 hours)

**Measure end-to-end latency:**

```python
# scripts/measure_latency.py
import time
import asyncio

async def measure_e2e_latency():
    """Measure WhatsApp → Website latency."""

    # 1. Submit poster
    submit_time = time.time()
    result = await submit_poster()

    # 2. Poll website for new event
    max_wait = 300  # 5 minutes
    while time.time() - submit_time < max_wait:
        events = await fetch_events()
        if result['poster_id'] in [e['poster_id'] for e in events]:
            latency = time.time() - submit_time
            print(f"✅ End-to-end latency: {latency:.1f}s")
            return latency

        await asyncio.sleep(10)

    print(f"❌ Event not enriched within {max_wait}s")
    return None
```

**Target:** <5 minutes from submission to website display

### 8.3: Documentation (2 hours)

**Create user guide:**

**File:** `docs/USER_GUIDE.md`

```markdown
# How to Submit Event Posters

## Via WhatsApp

1. Add our number: +1 415 XXX XXXX
2. Send poster image
3. Receive confirmation

## Via Telegram

1. Search: @localpulse_utrecht_bot
2. Send /start
3. Send poster image

## What Gets Accepted

- ✅ Concert posters with dates
- ✅ Theater/festival events
- ✅ DJ nights, cultural events

## What Gets Rejected

- ❌ Restaurant menus
- ❌ Product advertisements
- ❌ Duplicate submissions
```

**Create admin guide:**

**File:** `docs/ADMIN_GUIDE.md`

```markdown
# Admin Operations Guide

## Check System Status

\`\`\`bash
railway status
railway logs --service ingestion --tail 50
\`\`\`

## Manual Enrichment

\`\`\`sql
-- Reset failed enrichments
UPDATE posters SET status = 'pending_enrichment'
WHERE status = 'enrichment_failed';
\`\`\`

## Clear Test Data

\`\`\`sql
DELETE FROM events WHERE created_at < NOW() - INTERVAL '1 day';
\`\`\`
```

---

## Success Criteria

Phase 6-8 complete when:

✅ All containers access shared volume successfully  
✅ Database connections stable under load  
✅ End-to-end latency <5 minutes  
✅ Integration tests passing  
✅ Documentation complete

**Time:** 13-18 hours total for phases 6-8

---

## Phase 9: Launch Preparation (2-3 hours)

**Goal:** Soft launch to friends and family

### 9.1: Create Onboarding Materials (1 hour)

**Welcome message for new users:**

```
👋 Welcome to Local Pulse Utrecht!

I help you discover upcoming events in Utrecht.

How it works:
1. See an event poster? Send it to me!
2. I'll extract the event details
3. Find it on: localpulse.nl

Try it: Send me an event poster now!
```

**Share links:**

- WhatsApp: `https://wa.me/YOUR_NUMBER`
- Telegram: `https://t.me/localpulse_utrecht_bot`
- Website: `https://localpulse.nl`

### 9.2: Soft Launch (1 hour setup)

**Invite 5-10 initial users:**

1. Send them the welcome message
2. Ask them to submit 2-3 posters each
3. Monitor logs for issues
4. Collect feedback

**Monitoring checklist:**

- [ ] Watch Railway logs during first submissions
- [ ] Track acceptance/rejection rates
- [ ] Monitor API costs (Moondream, OpenRouter)
- [ ] Check website traffic

### 9.3: Iterate (Ongoing)

**Collect feedback on:**

- Submission experience (WhatsApp/Telegram)
- Response times
- Accuracy of enrichment
- Website usability

**Adjust based on feedback:**

- Improve prompts if classification accuracy drops
- Adjust polling interval if enrichment too slow
- Fix UI issues
- Add features users request

---

## Final Success Criteria

Complete system ready when:

✅ Friends/family successfully submit posters  
✅ Enrichment completes within 5 minutes  
✅ Events display correctly on website  
✅ No major errors or crashes  
✅ Positive user feedback  
✅ Costs within budget (<$30/month)

**Deliverable:** Production system serving real users!

---

## Reference Architecture

See [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) for:

- Complete system diagram
- Component interactions
- Storage architecture
- Cost projections
- Scaling considerations

**You're production-ready! 🎉**
