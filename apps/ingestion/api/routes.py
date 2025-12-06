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

from apps.ingestion.api.dependencies import (
    get_db_pool, 
    get_ingestion_pipeline, 
    get_combined_processor,
    verify_firebase_token,
)
from apps.ingestion.api.models import (
    HealthResponse,
    IngestionResponse,
    StatsResponse,
    UploadResponse,
)
from apps.ingestion.core.pipeline import PosterIngestionPipeline
from apps.ingestion.core.combined_processor import CombinedProcessor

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
            processing_time=result.processing_time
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


@router.post("/upload", response_model=UploadResponse)
async def upload_poster(
    file: UploadFile = File(...),
    processor: CombinedProcessor = Depends(get_combined_processor),
    user_email: str = Depends(verify_firebase_token)
):
    """
    Upload and process a poster through complete pipeline.
    
    Requires Firebase authentication - only whitelisted emails can upload.
    
    Runs: Detection → Crop → Dedupe → QR Decode → Vision Analysis
    
    This is the combined endpoint that runs both detection/deduplication
    AND vision analysis in a single call.
    
    - **Authorization**: Bearer <firebase_id_token>
    - **file**: Image file (JPEG, PNG) max 20MB
    - **Returns**: UploadResponse with acceptance and vision completion status
    """
    logger.info(f"📥 Received upload from {user_email}: {file.filename}")
    
    # Validate file type
    if not file.content_type.startswith('image/'):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type: {file.content_type}. Must be image."
        )
    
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
        
        # Run combined pipeline
        import time
        start_time = time.time()
        result = await processor.process_image(temp_file.name)
        processing_time = time.time() - start_time
        
        # Build event URL if accepted
        event_url = None
        if result.accepted and result.poster_id:
            site_url = os.getenv("SITE_URL", "https://www.localpulse.nl")
            event_url = f"{site_url}/event/{result.poster_id}/"
        
        # Build response
        response = UploadResponse(
            success=result.accepted,  # Frontend expects 'success' field
            accepted=result.accepted,
            poster_id=result.poster_id,
            event_url=event_url,
            event_title=result.event_title,
            venue_name=result.venue_name,
            rejection_reason=result.rejection_reason,
            is_duplicate=result.is_duplicate,
            duplicate_poster_id=result.duplicate_poster_id,
            sscd_similarity=result.sscd_similarity,
            processing_time=processing_time,
            vision_completed=result.vision_completed
        )
        
        logger.info(
            f"✅ Upload by {user_email} complete: "
            f"accepted={result.accepted}, "
            f"duplicate={result.is_duplicate}, "
            f"vision={result.vision_completed}, "
            f"time={processing_time:.2f}s"
        )
        
        return response
        
    except Exception as e:
        logger.error(f"❌ Combined pipeline failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Pipeline failed: {str(e)}"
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
        rejected_no_poster=stats.get('rejected_no_poster', 0),
        rejected_duplicate=stats.get('rejected_duplicate', 0),
        acceptance_rate=stats.get('acceptance_rate', 0.0),
        avg_processing_time=stats.get('avg_processing_time', 0.0)
    )


