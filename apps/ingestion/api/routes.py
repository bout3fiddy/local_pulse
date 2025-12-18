"""
Ingestion API Routes

Purpose:
    API endpoints for poster ingestion service.
"""

import json
import logging
import os
import tempfile
from pathlib import Path

from asyncpg import Pool
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from apps.ingestion.api.dependencies import (
    get_db_pool, 
    get_ingestion_pipeline, 
    get_combined_processor,
    verify_upload_token,
)
from apps.ingestion.api.models import (
    HealthResponse,
    IngestionResponse,
    StatsResponse,
    UploadRequest,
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
    user_provided_urls: str = Form(None),
    location_hint: str = Form(None),
    extra_context: str = Form(None),
    ticketing_url: str = Form(None),
    processor: CombinedProcessor = Depends(get_combined_processor),
    user_email: str = Depends(verify_upload_token)
):
    """
    Upload and process a poster through Stage 1 ingestion pipeline.
    
    Requires Supabase authentication - only whitelisted emails can upload.
    
    Stage 1 Pipeline: SSCD Dedupe → QR Decode → Store (no vision, no Moondream)
    
    - **Authorization**: Bearer <supabase_jwt_token>
    - **file**: Image file (JPEG, PNG) max 20MB
    - **user_provided_urls**: Optional JSON array of website URLs (HTTP/HTTPS, max 2000 chars each)
    - **location_hint**: Optional location hint for venue resolution (max 255 chars)
    - **extra_context**: Optional additional context (max 5000 chars)
    - **ticketing_url**: Optional ticketing URL (HTTP/HTTPS, max 2000 chars)
    - **Returns**: UploadResponse with acceptance status and existing_event_url if duplicate
    """
    logger.info(f"📥 Received upload from {user_email}: {file.filename}")
    
    # Validate file type
    if not file.content_type.startswith('image/'):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type: {file.content_type}. Must be image."
        )
    
    # Parse URLs from JSON string
    urls_list = None
    if user_provided_urls:
        try:
            urls_list = json.loads(user_provided_urls)
            if not isinstance(urls_list, list):
                raise ValueError('user_provided_urls must be a JSON array')
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid JSON in user_provided_urls: {e}")
    
    # Validate and prepare metadata
    try:
        metadata = UploadRequest(
            user_provided_urls=urls_list,
            location_hint=location_hint,
            extra_context=extra_context,
            ticketing_url=ticketing_url
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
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
        
        # Run Stage 1 pipeline
        import time
        start_time = time.time()
        result = await processor.process_image(
            temp_file.name,
            metadata={
                'user_provided_urls': metadata.user_provided_urls,
                'location_hint': metadata.location_hint,
                'extra_context': metadata.extra_context,
                'ticketing_url': metadata.ticketing_url,
                'uploaded_by': user_email
            }
        )
        processing_time = time.time() - start_time
        
        # In LOCAL_MODE, wait for enrichment to complete before returning
        # Check poster status to see if enrichment is done
        event_url = None
        event_title = result.event_title
        venue_name = result.venue_name
        
        if result.accepted and result.poster_id and os.getenv("LOCAL_MODE") == "true":
            # Wait for enrichment to complete (check status every 0.5s, max 60s)
            import asyncio
            from apps.ingestion.api.dependencies import get_database_pool
            
            max_wait = 60.0
            check_interval = 0.5
            waited = 0.0
            
            db_pool = await get_database_pool()
            async with db_pool.acquire() as conn:
                while waited < max_wait:
                    status_row = await conn.fetchrow(
                        "SELECT status FROM posters WHERE poster_id = $1",
                        result.poster_id
                    )
                    
                    if status_row and status_row['status'] == 'enriched':
                        # Enrichment complete! Get event details
                        event_row = await conn.fetchrow("""
                            SELECT e.title, ven.name as venue_name
                            FROM posters p
                            LEFT JOIN events e ON p.poster_id = e.poster_id
                            LEFT JOIN entities ven ON p.poster_id = ven.poster_id 
                                AND ven.entity_type IN ('Venue', 'venue', 'VENUE')
                            WHERE p.poster_id = $1
                            ORDER BY ven.confidence DESC NULLS LAST
                            LIMIT 1
                        """, result.poster_id)
                        
                        if event_row:
                            event_title = event_row.get('title')
                            venue_name = event_row.get('venue_name')
                        break
                    
                    await asyncio.sleep(check_interval)
                    waited += check_interval
                
                if waited >= max_wait:
                    logger.warning(f"⏱️  Enrichment timeout for {result.poster_id} after {max_wait}s")
                else:
                    logger.info(f"✅ Enrichment completed for {result.poster_id} (waited {waited:.1f}s)")
        
        # Build event URL if accepted
        if result.accepted and result.poster_id:
            site_url = os.getenv("SITE_URL", "https://www.localpulse.nl")
            event_url = f"{site_url}/event/{result.poster_id}/"
        
        # Build response
        response = UploadResponse(
            success=result.accepted,  # Frontend expects 'success' field
            accepted=result.accepted,
            poster_id=result.poster_id,
            event_url=event_url,
            existing_event_url=result.existing_event_url,  # NEW: URL to duplicate if found
            event_title=event_title,
            venue_name=venue_name,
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
            f"time={processing_time:.2f}s"
        )
        
        return response
        
    except Exception as e:
        logger.error(f"❌ Stage 1 pipeline failed: {e}", exc_info=True)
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
    """
    # Check database connection
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        db_connected = True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_connected = False

    return HealthResponse(
        status="healthy" if db_connected else "degraded",
        version="1.0.0",
        database_connected=db_connected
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


