# Phase 1: Core API Service - Detailed Execution Guide

**Goal:** Turn local ingestion code into production FastAPI service

**Prerequisites:**

- ✅ Existing ingestion pipeline at `de_onderbuik/ingest_poster.py`
- ✅ Database utilities at `de_onderbuik/core/database.py`
- ✅ All dependencies in `pyproject.toml`

---

## Step-by-Step Execution

### Step 1.1: Create Project Structure (5 min)

**Create directories:**

```bash
mkdir -p apps/ingestion_api
touch apps/__init__.py
touch apps/ingestion_api/__init__.py
touch apps/ingestion_api/main.py
touch apps/ingestion_api/routes.py
touch apps/ingestion_api/models.py
touch apps/ingestion_api/dependencies.py
```

**Project structure after:**

```
local_pulse/
├── apps/
│   ├── __init__.py
│   └── ingestion_api/
│       ├── __init__.py
│       ├── main.py          # FastAPI app initialization
│       ├── routes.py         # API endpoints
│       ├── models.py         # Pydantic request/response models
│       └── dependencies.py   # Dependency injection (DB pool, etc.)
├── de_onderbuik/
│   ├── ingest_poster.py     # EXISTING: PosterIngestionPipeline
│   └── core/
│       └── database.py      # EXISTING: get_database_pool()
```

### Step 1.2: Add Dependencies (2 min)

**Check if FastAPI is installed:**

```bash
poetry show fastapi
```

**If not installed, add:**

```bash
poetry add fastapi uvicorn[standard] python-multipart
```

**Dependencies needed:**

- `fastapi` - Web framework
- `uvicorn` - ASGI server
- `python-multipart` - For file uploads

### Step 1.3: Create Pydantic Models (10 min)

**File:** `apps/ingestion_api/models.py`

**Purpose:** Define request/response schemas

**Code:**

```python
"""
Request and Response Models for Ingestion API

Purpose:
    Pydantic models for API request validation and response serialization.
"""

from typing import Optional
from pydantic import BaseModel, Field


class IngestionResponse(BaseModel):
    """
    Response model for poster ingestion.

    @param accepted: Whether poster was accepted
    @param is_event_poster: Classification result (if detected)
    @param rejection_reason: Reason for rejection (if rejected)
    @param poster_id: Database ID (if accepted)
    @param processing_time: Total processing time in seconds
    @param classification_confidence: Moondream confidence score
    """
    accepted: bool
    is_event_poster: Optional[bool] = None
    rejection_reason: Optional[str] = None
    poster_id: Optional[str] = None
    processing_time: float
    classification_confidence: Optional[float] = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    version: str = "1.0.0"
    database_connected: bool
    moondream_api_configured: bool


class StatsResponse(BaseModel):
    """Ingestion statistics response."""
    total_ingested: int
    accepted: int
    rejected: int
    rejected_non_event: int
    rejected_duplicate: int
    acceptance_rate: float
    avg_processing_time: float


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None
```

**What to copy:** This entire file, save as-is

### Step 1.4: Create Dependencies (15 min)

**File:** `apps/ingestion_api/dependencies.py`

**Purpose:** Dependency injection for database, services, etc.

**Code:**

```python
"""
FastAPI Dependencies

Purpose:
    Dependency injection for database pool, ingestion pipeline, etc.
"""

import logging
import os
from typing import AsyncGenerator

from asyncpg import Pool
from fastapi import HTTPException

from de_onderbuik.core.database import get_database_pool
from de_onderbuik.ingest_poster import PosterIngestionPipeline

logger = logging.getLogger(__name__)

# Global database pool (initialized on startup)
_db_pool: Pool = None
_ingestion_pipeline: PosterIngestionPipeline = None


async def init_app_state():
    """
    Initialize application state (database, services).

    Call this on FastAPI startup event.
    """
    global _db_pool, _ingestion_pipeline

    logger.info("Initializing application state...")

    # Initialize database pool
    _db_pool = await get_database_pool()
    logger.info("✅ Database pool initialized")

    # Initialize ingestion pipeline
    _ingestion_pipeline = PosterIngestionPipeline(
        db_pool=_db_pool,
        storage_dir=os.getenv("POSTER_STORAGE_DIR", "storage/posters"),
        similarity_threshold=float(os.getenv("SSCD_THRESHOLD", "0.80"))
    )
    logger.info("✅ Ingestion pipeline initialized")


async def shutdown_app_state():
    """
    Shutdown application state.

    Call this on FastAPI shutdown event.
    """
    global _db_pool

    if _db_pool:
        await _db_pool.close()
        logger.info("✅ Database pool closed")


async def get_ingestion_pipeline() -> PosterIngestionPipeline:
    """
    Dependency injection for ingestion pipeline.

    Usage in routes:
        async def endpoint(pipeline = Depends(get_ingestion_pipeline)):
            result = await pipeline.ingest(...)
    """
    if _ingestion_pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Ingestion pipeline not initialized"
        )
    return _ingestion_pipeline


async def get_db_pool() -> Pool:
    """Dependency injection for database pool."""
    if _db_pool is None:
        raise HTTPException(
            status_code=503,
            detail="Database not connected"
        )
    return _db_pool
```

**What to copy:** This entire file, save as-is

### Step 1.5: Create API Routes (20 min)

**File:** `apps/ingestion_api/routes.py`

**Purpose:** API endpoint implementations

**Code:**

```python
"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
"""

import logging
import os
import tempfile
from pathlib import Path

from asyncpg import Pool
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from apps.ingestion_api.dependencies import get_db_pool, get_ingestion_pipeline
from apps.ingestion_api.models import (
    ErrorResponse,
    HealthResponse,
    IngestionResponse,
    StatsResponse,
)
from de_onderbuik.ingest_poster import PosterIngestionPipeline

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/ingest", response_model=IngestionResponse)
async def ingest_poster(
    file: UploadFile = File(...),
    pipeline: PosterIngestionPipeline = Depends(get_ingestion_pipeline)
):
    """
    Ingest a poster image.

    Accepts image upload, runs detection, classification, and deduplication.

    - **file**: Image file (JPEG, PNG) max 20MB
    - **Returns**: IngestionResponse with acceptance status
    """
    logger.info(f"📥 Received poster upload: {file.filename}")

    # Validate file type
    if not file.content_type.startswith('image/'):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type: {file.content_type}. Must be image."
        )

    # Save to temporary file
    temp_file = None
    try:
        # Create temp file with original extension
        suffix = Path(file.filename).suffix or '.jpg'
        temp_file = tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
            dir='/tmp'
        )

        # Write uploaded file
        content = await file.read()
        temp_file.write(content)
        temp_file.close()

        logger.info(f"💾 Saved to temp file: {temp_file.name}")

        # Run ingestion pipeline
        result = await pipeline.ingest(temp_file.name)

        # Build response
        response = IngestionResponse(
            accepted=result.accepted,
            is_event_poster=result.is_event_poster,
            rejection_reason=result.rejection_reason,
            poster_id=result.stored_path,
            processing_time=result.processing_time,
            classification_confidence=result.classification_confidence
        )

        logger.info(
            f"✅ Ingestion complete: "
            f"accepted={result.accepted}, "
            f"time={result.processing_time:.2f}s"
        )

        return response

    except Exception as e:
        logger.error(f"❌ Ingestion failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Ingestion failed: {str(e)}"
        )

    finally:
        # Cleanup temp file
        if temp_file and os.path.exists(temp_file.name):
            os.remove(temp_file.name)
            logger.debug(f"🗑️  Deleted temp file: {temp_file.name}")


@router.get("/health", response_model=HealthResponse)
async def health_check(db_pool: Pool = Depends(get_db_pool)):
    """
    Health check endpoint.

    Verifies:
    - API is running
    - Database is connected
    - Moondream API key is configured
    """
    # Check database connection
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        db_connected = True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_connected = False

    # Check Moondream API key
    moondream_configured = bool(os.getenv('MOONDREAM_API_KEY'))

    return HealthResponse(
        status="healthy" if db_connected else "degraded",
        version="1.0.0",
        database_connected=db_connected,
        moondream_api_configured=moondream_configured
    )


@router.get("/stats", response_model=StatsResponse)
async def get_stats(
    pipeline: PosterIngestionPipeline = Depends(get_ingestion_pipeline)
):
    """
    Get ingestion pipeline statistics.

    Returns acceptance rates, rejection breakdown, performance metrics.
    """
    stats = pipeline.get_statistics()

    return StatsResponse(
        total_ingested=stats.get('total_ingested', 0),
        accepted=stats.get('accepted', 0),
        rejected=stats.get('rejected', 0),
        rejected_non_event=stats.get('rejected_non_event', 0),
        rejected_duplicate=stats.get('rejected_duplicate', 0),
        acceptance_rate=stats.get('acceptance_rate', 0.0),
        avg_processing_time=stats.get('avg_processing_time', 0.0)
    )
```

**What to copy:** This entire file, save as-is

### Step 1.6: Create Main App (10 min)

**File:** `apps/ingestion_api/main.py`

**Purpose:** FastAPI application initialization

**Code:**

```python
"""
Ingestion API Service

Purpose:
    FastAPI service exposing poster ingestion pipeline via REST API.

Usage:
    poetry run uvicorn apps.ingestion_api.main:app --reload --port 8000
"""

import logging

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.ingestion_api.dependencies import init_app_state, shutdown_app_state
from apps.ingestion_api.routes import router

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Create FastAPI app
app = FastAPI(
    title="Local Pulse Ingestion API",
    description="Poster ingestion service with detection, classification, and deduplication",
    version="1.0.0"
)

# Add CORS middleware (allow web frontend to call API)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router, prefix="/api/v1")

# Startup event
@app.on_event("startup")
async def startup():
    """Initialize services on startup."""
    await init_app_state()

# Shutdown event
@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    await shutdown_app_state()


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "service": "Local Pulse Ingestion API",
        "version": "1.0.0",
        "endpoints": {
            "ingest": "POST /api/v1/ingest",
            "health": "GET /api/v1/health",
            "stats": "GET /api/v1/stats"
        }
    }
```

**What to copy:** This entire file, save as-is

### Step 1.7: Test Locally (10 min)

**Run the API:**

```bash
cd /Users/swadhinnanda/Projects/git/local_pulse
poetry run uvicorn apps.ingestion_api.main:app --reload --port 8000
```

**Test endpoints:**

```bash
# 1. Test health check
curl http://localhost:8000/api/v1/health

# Expected: {"status":"healthy","version":"1.0.0",...}

# 2. Test ingestion
curl -X POST http://localhost:8000/api/v1/ingest \
  -F "file=@images/IMG_8257.jpg"

# Expected: {"accepted":true/false, "processing_time":..., ...}

# 3. Test stats
curl http://localhost:8000/api/v1/stats

# Expected: {"total_ingested":1, "accepted":..., ...}
```

### Step 1.8: Verify Results (5 min)

**Check storage:**

```bash
ls storage/posters/accepted/
# Should see new cropped poster if accepted
```

**Check database:**

```bash
poetry run python -c "
import asyncio
from de_onderbuik.core.database import get_database_pool

async def check():
    pool = await get_database_pool()
    count = await pool.fetchval('SELECT COUNT(*) FROM posters')
    print(f'Posters in database: {count}')
    await pool.close()

asyncio.run(check())
"
```

---

## Exact Imports and Paths

**Key imports for each file:**

```python
# apps/ingestion_api/dependencies.py
from de_onderbuik.core.database import get_database_pool  # ← Line 11 in database.py
from de_onderbuik.ingest_poster import PosterIngestionPipeline  # ← Line 245 in ingest_poster.py

# apps/ingestion_api/routes.py
from apps.ingestion_api.dependencies import get_db_pool, get_ingestion_pipeline
from apps.ingestion_api.models import IngestionResponse, HealthResponse, ...
from de_onderbuik.ingest_poster import PosterIngestionPipeline  # Type hint only

# apps/ingestion_api/main.py
from apps.ingestion_api.dependencies import init_app_state, shutdown_app_state
from apps.ingestion_api.routes import router
```

---

## Configuration Required

**Environment variables needed:**

```bash
# .env file must have:
DATABASE_URL=postgresql://user@localhost:5432/de_onderbuik_db
MOONDREAM_API_KEY=your_key_here
OPENROUTER_API_KEY=your_key_here  # For enrichment
POSTER_STORAGE_DIR=storage/posters  # Optional, defaults to this
SSCD_THRESHOLD=0.80  # Optional, defaults to 0.80
```

---

## Testing Checklist

After completing all steps, verify:

- [ ] ✅ `poetry run uvicorn apps.ingestion_api.main:app` starts without errors
- [ ] ✅ `http://localhost:8000` shows API info
- [ ] ✅ `http://localhost:8000/docs` shows Swagger UI
- [ ] ✅ `GET /api/v1/health` returns healthy status
- [ ] ✅ `POST /api/v1/ingest` accepts image and returns result
- [ ] ✅ Accepted posters appear in `storage/posters/accepted/`
- [ ] ✅ Database count increases after accepting poster
- [ ] ✅ Non-event posters are rejected correctly
- [ ] ✅ Duplicate posters are rejected correctly

---

## Common Issues & Solutions

**Issue 1: Import errors**

```
ModuleNotFoundError: No module named 'apps'
```

**Solution:** Run from project root, add `apps/` to PYTHONPATH:

```bash
export PYTHONPATH="${PYTHONPATH}:${PWD}"
```

**Issue 2: Database connection fails**

```
Database not connected
```

**Solution:** Check `DATABASE_URL` in `.env`, ensure PostgreSQL is running:

```bash
pg_isready -h localhost -p 5432
```

**Issue 3: File upload fails**

```
422 Unprocessable Entity
```

**Solution:** Ensure `python-multipart` is installed:

```bash
poetry add python-multipart
```

---

## Success Criteria

Phase 1 is complete when:

✅ FastAPI service runs locally without errors  
✅ All 3 endpoints work (`/ingest`, `/health`, `/stats`)  
✅ Can upload poster via API and get response  
✅ Ingestion pipeline runs successfully through API  
✅ Results are stored correctly (volume + database)  
✅ Error cases handled gracefully (non-events, duplicates, invalid files)

**Time Spent:** Should be 3-4 hours if following this guide exactly

**Next Step:** Phase 2 - Deploy this API to Railway

---

## Deliverable

At end of Phase 1, you should have:

- Working API service running locally
- 3 endpoints tested and verified
- Code ready to deploy to Railway
- Confidence that the API wrapper works correctly
