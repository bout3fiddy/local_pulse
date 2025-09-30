# Phase 4: Enrichment Worker - Detailed Execution Guide

**Goal:** Automatic background enrichment of pending posters

**Prerequisites:**

- ✅ Phase 2 complete (Railway deployment with volume + database)
- ✅ Existing enrichment pipeline at `de_onderbuik/scrapers/extract.py`

**Reference:** See [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) - Component 2: Enrichment Processing Service

---

## Architecture Context

**From PRODUCTION_ARCHITECTURE.md:**

- Separate Railway container from ingestion service
- Shares same PostgreSQL database
- Shares same Railway Volume (reads cropped posters)
- Polls for `status = 'pending_enrichment'`
- Uses PostgreSQL SKIP LOCKED for concurrency safety

---

## Step 4.1: Create Worker Structure (5 min)

**Create directories:**

```bash
mkdir -p apps/enrichment_worker
touch apps/enrichment_worker/__init__.py
touch apps/enrichment_worker/main.py
touch apps/enrichment_worker/config.py
```

### Step 4.2: Create Worker Configuration (10 min)

**File:** `apps/enrichment_worker/config.py`

**Code:**

```python
"""
Enrichment Worker Configuration

Purpose:
    Configuration for background enrichment worker.
"""

import os
from dataclasses import dataclass


@dataclass
class WorkerConfig:
    """Worker configuration from environment variables."""

    # Database
    database_url: str

    # Polling
    poll_interval_seconds: int = 60  # 1 minute
    batch_size: int = 10  # Process 10 posters per batch

    # Storage
    storage_base_path: str = "/app/storage"

    # Retry
    max_retries: int = 3
    retry_delay_seconds: int = 300  # 5 minutes

    @classmethod
    def from_env(cls) -> 'WorkerConfig':
        """Load configuration from environment variables."""
        return cls(
            database_url=os.getenv('DATABASE_URL'),
            poll_interval_seconds=int(os.getenv('POLL_INTERVAL', '60')),
            batch_size=int(os.getenv('BATCH_SIZE', '10')),
            storage_base_path=os.getenv('STORAGE_BASE_PATH', '/app/storage'),
            max_retries=int(os.getenv('MAX_RETRIES', '3')),
            retry_delay_seconds=int(os.getenv('RETRY_DELAY', '300'))
        )
```

### Step 4.3: Create Enrichment Worker (45 min)

**File:** `apps/enrichment_worker/main.py`

**Code:**

```python
"""
Enrichment Worker - Background Poster Enrichment Service

Purpose:
    Background worker that polls for pending posters, enriches them using
    the vision pipeline, and stores results in events table.

Usage:
    poetry run python -m apps.enrichment_worker.main
"""

import asyncio
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

from apps.enrichment_worker.config import WorkerConfig
from de_onderbuik.core.database import get_database_pool
from de_onderbuik.scrapers.extract import Extractor

# Load environment
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class EnrichmentWorker:
    """
    Background worker for enriching pending posters.

    Polls database for posters with status='pending_enrichment',
    runs enrichment pipeline, and stores results in events table.
    """

    def __init__(self, config: WorkerConfig, db_pool: asyncpg.Pool):
        self.config = config
        self.db_pool = db_pool
        self.extractor = Extractor()
        self.running = False

        # Statistics
        self.stats = {
            'total_processed': 0,
            'successful': 0,
            'failed': 0,
            'start_time': datetime.now()
        }

    async def fetch_pending_posters(self) -> list:
        """
        Fetch pending posters using SKIP LOCKED for concurrency safety.

        Uses PostgreSQL 17/18 SKIP LOCKED to prevent multiple workers
        from processing the same poster.
        """
        query = """
            SELECT poster_id, file_path, created_at
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY created_at ASC
            LIMIT $1
            FOR UPDATE SKIP LOCKED
        """

        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(query, self.config.batch_size)

        return rows

    async def enrich_poster(self, poster_id: str, file_path: str) -> dict:
        """
        Run enrichment pipeline on a single poster.

        @param poster_id: Poster UUID
        @param file_path: Relative path in volume
        @return: Enriched event data
        """
        # Construct full path from volume mount
        full_path = Path(self.config.storage_base_path) / file_path

        if not full_path.exists():
            raise FileNotFoundError(f"Poster not found in volume: {full_path}")

        logger.info(f"🎨 Enriching poster: {poster_id}")

        # Run existing enrichment pipeline
        # From de_onderbuik/scrapers/extract.py
        enriched_json = await self.extractor.extract_and_enrich(
            image_source=str(full_path),
            max_entities=10,
            display_progress=False,
            force_enrichment=True
        )

        # Parse enriched JSON
        import json
        enriched_data = json.loads(enriched_json)

        logger.info(f"✅ Enrichment complete for {poster_id}")

        return enriched_data

    async def store_enriched_event(self, poster_id: str, enriched_data: dict):
        """
        Store enriched data in events table.

        @param poster_id: Poster UUID
        @param enriched_data: Enriched event data from pipeline
        """
        # Extract key fields from enriched_data
        vision = enriched_data.get('vision_analysis', {})
        entities = enriched_data.get('entities', [])

        # Find venue and artists
        venue = next((e for e in entities if e.get('entity_type') == 'Venue'), None)
        artists = [e for e in entities if e.get('entity_type') in ['Artist', 'Performer']]

        # Extract event details from vision analysis
        title = vision.get('event_title', 'Unknown Event')
        description = vision.get('description', '')

        # Insert into events table
        query = """
            INSERT INTO events (
                poster_id,
                enriched_data,
                title,
                venue_name,
                venue_address,
                event_date,
                artists,
                status,
                created_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            RETURNING event_id
        """

        async with self.db_pool.acquire() as conn:
            event_id = await conn.fetchval(
                query,
                poster_id,
                enriched_data,  # Full JSON
                title,
                venue.get('name') if venue else None,
                venue.get('address') if venue else None,
                None,  # Parse date from vision_analysis if available
                [a.get('name') for a in artists],
                'enriched',
                datetime.now()
            )

        logger.info(f"💾 Stored event: {event_id}")
        return event_id

    async def mark_enriched(self, poster_id: str):
        """Mark poster as successfully enriched."""
        query = """
            UPDATE posters
            SET status = 'enriched', updated_at = NOW()
            WHERE poster_id = $1
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute(query, poster_id)

    async def mark_failed(self, poster_id: str, error_message: str):
        """Mark poster enrichment as failed."""
        query = """
            UPDATE posters
            SET status = 'enrichment_failed',
                error_message = $2,
                updated_at = NOW()
            WHERE poster_id = $1
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute(query, poster_id, error_message)

    async def process_batch(self):
        """Process one batch of pending posters."""
        pending = await self.fetch_pending_posters()

        if not pending:
            logger.debug("No pending posters")
            return 0

        logger.info(f"📦 Processing batch of {len(pending)} posters")

        for row in pending:
            poster_id = str(row['poster_id'])
            file_path = row['file_path']

            try:
                # Enrich poster
                enriched_data = await self.enrich_poster(poster_id, file_path)

                # Store event
                await self.store_enriched_event(poster_id, enriched_data)

                # Mark complete
                await self.mark_enriched(poster_id)

                self.stats['successful'] += 1
                logger.info(f"✅ Successfully processed {poster_id}")

            except Exception as e:
                logger.error(f"❌ Failed to process {poster_id}: {e}")
                await self.mark_failed(poster_id, str(e))
                self.stats['failed'] += 1

            self.stats['total_processed'] += 1

        return len(pending)

    async def run(self):
        """Main worker loop."""
        self.running = True
        logger.info("🚀 Enrichment worker started")
        logger.info(f"   Poll interval: {self.config.poll_interval_seconds}s")
        logger.info(f"   Batch size: {self.config.batch_size}")

        while self.running:
            try:
                processed = await self.process_batch()

                if processed > 0:
                    logger.info(
                        f"📊 Stats: {self.stats['successful']} successful, "
                        f"{self.stats['failed']} failed, "
                        f"{self.stats['total_processed']} total"
                    )

            except Exception as e:
                logger.error(f"❌ Worker error: {e}")

            # Wait before next poll
            await asyncio.sleep(self.config.poll_interval_seconds)

    def stop(self):
        """Stop the worker gracefully."""
        logger.info("🛑 Stopping worker...")
        self.running = False


async def main():
    """Main entry point for enrichment worker."""
    logger.info("="*70)
    logger.info("ENRICHMENT WORKER STARTING")
    logger.info("="*70)

    # Load configuration
    config = WorkerConfig.from_env()

    if not config.database_url:
        logger.error("❌ DATABASE_URL not set")
        sys.exit(1)

    # Initialize database pool
    db_pool = await get_database_pool()
    logger.info("✅ Database connected")

    # Create and run worker
    worker = EnrichmentWorker(config, db_pool)

    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("⚠️  Received interrupt signal")
        worker.stop()
    finally:
        await db_pool.close()
        logger.info("✅ Worker shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
```

**What to copy:** This entire file

### Step 4.4: Create Worker Railway Service (15 min)

**Create new Railway service:**

```bash
# In Railway dashboard:
# 1. Click "New" → "Empty Service"
# 2. Name: local-pulse-enrichment-worker
# 3. Connect to same GitHub repo
# 4. Select same branch
```

**Create worker railway.toml:**

**File:** `railway.worker.toml` (different from main railway.toml)

**Code:**

```toml
# Railway Configuration for Enrichment Worker

[build]
builder = "NIXPACKS"
buildCommand = "poetry install --no-dev"

[deploy]
startCommand = "poetry run python -m apps.enrichment_worker.main"
restartPolicyType = "ALWAYS"  # Always restart if crashes
restartPolicyMaxRetries = 999  # Infinite retries

# Mount SAME volume as ingestion service
[[deploy.volumes]]
mountPath = "/app/storage"
name = "poster-storage"  # Must match ingestion service volume name

[env]
# Set in Railway dashboard
# DATABASE_URL = shared with ingestion service
# POLL_INTERVAL = 60
# BATCH_SIZE = 10
```

**Configure in Railway dashboard:**

1. Service → Settings → Config file: `railway.worker.toml`
2. Service → Variables → Add all env vars
3. Service → Settings → Volume → Attach `poster-storage`

### Step 4.5: Deploy Worker (5 min)

```bash
# Deploy worker service
railway up --service enrichment-worker
```

**Watch worker logs:**

```bash
railway logs --service enrichment-worker --follow
```

**Expected output:**

```
🚀 Enrichment worker started
   Poll interval: 60s
   Batch size: 10
📦 Processing batch of 3 posters
🎨 Enriching poster: abc-123-def...
✅ Enrichment complete
💾 Stored event: xyz-789...
✅ Successfully processed abc-123-def
📊 Stats: 1 successful, 0 failed, 1 total
```

---

## Testing Checklist

- [ ] ✅ Worker starts without errors
- [ ] ✅ Polls database every 60 seconds
- [ ] ✅ Processes pending posters automatically
- [ ] ✅ Can read images from Railway Volume
- [ ] ✅ Enrichment pipeline runs successfully
- [ ] ✅ Events stored in database
- [ ] ✅ Poster status updated to 'enriched'
- [ ] ✅ Failed posters marked as 'enrichment_failed'
- [ ] ✅ Worker survives errors (keeps running)

---

## Success Criteria

Phase 4 is complete when:

✅ Worker deployed as separate Railway service  
✅ Shares volume and database with ingestion service  
✅ Automatically processes pending posters  
✅ End-to-end test: Submit poster → Auto-enriched within 5 minutes  
✅ Failed enrichments logged and tracked  
✅ Worker runs continuously without manual intervention

**Time Spent:** 4-5 hours

**Next Step:** Phase 5 - Web Frontend

**Reference:** [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) for trigger mechanism options
