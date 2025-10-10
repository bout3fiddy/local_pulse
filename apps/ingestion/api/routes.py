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

from apps.ingestion.api.dependencies import get_db_pool, get_ingestion_pipeline
from apps.ingestion.api.models import (
    ErrorResponse,
    HealthResponse,
    IngestionResponse,
    StatsResponse,
)
from apps.ingestion.core.pipeline import PosterIngestionPipeline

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


