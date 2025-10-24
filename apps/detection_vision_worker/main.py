"""
Combined Detection & Vision Worker - FastAPI Service

Purpose:
    Unified HTTP API merging duplicate detection and vision analysis.
    Replaces separate Stage 1 (ingestion) and Stage 2 (vision) workers.
    
Workflow:
    1. Fetch pending upload requests from database/API
    2. Run Moondream poster detection and cropping
    3. Extract SSCD embedding and check for duplicates
    4. If unique: Store poster, decode QR codes, run vision analysis
    5. Store results in vision_analysis table
    6. Update poster status to 'pending_enrichment' (no vision_status)
    
Key Changes from Original Architecture:
    - Combines ingestion pipeline with vision processing
    - Eliminates 'pending_vision' intermediate status
    - QR detection included, but website scraping moved to Stage 3
    - Single container with both torch (SSCD) and qreader (QR) models
"""

import logging
import sys
import time
from datetime import datetime
from typing import Optional

import asyncpg
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from apps.detection_vision_worker.processor import CombinedProcessor
from apps.detection_vision_worker.config import load_config

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

# Create FastAPI app
app = FastAPI(
    title="Combined Detection & Vision Worker API",
    description="Unified service for poster detection, deduplication, and vision analysis",
    version="2.0.0"
)

# Global state
_db_pool: Optional[asyncpg.Pool] = None
_processor: Optional[CombinedProcessor] = None
_config = None


@app.on_event("startup")
async def startup():
    """Initialize combined worker on startup."""
    global _db_pool, _processor, _config
    
    logger.info("🚀 Initializing combined detection & vision worker...")
    
    _config = load_config()
    
    # Initialize database pool
    logger.info("📊 Connecting to database...")
    _db_pool = await asyncpg.create_pool(
        _config.database_url,
        min_size=1,
        max_size=5,
        command_timeout=60
    )
    
    # Test connection
    async with _db_pool.acquire() as conn:
        version = await conn.fetchval('SELECT version()')
        logger.info(f"✅ Database connected: {version.split()[0:2]}")
    
    # Initialize combined processor
    logger.info("🔧 Initializing combined processor...")
    _processor = CombinedProcessor(
        db_pool=_db_pool,
        config=_config
    )
    
    logger.info("✅ Combined worker ready")
    logger.info("   Pipeline: Detection → Dedupe → QR Decode → Vision Analysis")
    logger.info(f"   Vision model: {_config.vision_model}")
    logger.info(f"   Similarity threshold: {_config.similarity_threshold}")


@app.on_event("shutdown")
async def shutdown():
    """Cleanup resources."""
    global _db_pool
    
    if _db_pool:
        await _db_pool.close()
        logger.info("✅ Database connection closed")


class ProcessRequest(BaseModel):
    """Request model for process endpoint."""
    poster_id: Optional[str] = None  # Optional - processes batch if not specified
    force_reprocess: bool = False


class UploadResponse(BaseModel):
    """Response model for upload endpoint."""
    accepted: bool
    poster_id: Optional[str] = None
    rejection_reason: Optional[str] = None
    is_duplicate: bool = False
    duplicate_poster_id: Optional[str] = None
    sscd_similarity: Optional[float] = None
    processing_time: float
    vision_completed: bool = False


@app.post("/upload", response_model=UploadResponse)
async def upload_poster(file: UploadFile = File(...)):
    """
    Upload and process a poster image through complete pipeline.
    
    Runs: Detection → Crop → Dedupe → QR Decode → Vision Analysis
    
    @param file: Image file (JPEG, PNG) max 20MB
    @return: UploadResponse with acceptance status and processing details
    """
    if _processor is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    logger.info(f"📥 Received poster upload: {file.filename}")
    
    # Validate file type
    if not file.content_type.startswith('image/'):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type: {file.content_type}. Must be image."
        )
    
    import tempfile
    from pathlib import Path
    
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
        
        # Run combined pipeline
        start_time = time.time()
        result = await _processor.process_image(temp_file.name)
        processing_time = time.time() - start_time
        
        # Build response
        response = UploadResponse(
            accepted=result.accepted,
            poster_id=result.poster_id,
            rejection_reason=result.rejection_reason,
            is_duplicate=result.is_duplicate,
            duplicate_poster_id=result.duplicate_poster_id,
            sscd_similarity=result.sscd_similarity,
            processing_time=processing_time,
            vision_completed=result.vision_completed
        )
        
        logger.info(
            f"✅ Pipeline complete: "
            f"accepted={result.accepted}, "
            f"duplicate={result.is_duplicate}, "
            f"vision={result.vision_completed}, "
            f"time={processing_time:.2f}s"
        )
        
        return response
        
    except Exception as e:
        logger.error(f"❌ Pipeline failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Pipeline failed: {str(e)}"
        )
    
    finally:
        # Cleanup temp file
        if temp_file:
            import os
            if os.path.exists(temp_file.name):
                os.remove(temp_file.name)
                logger.debug(f"🗑️  Deleted temp file: {temp_file.name}")


@app.post("/process")
async def process_pending(request: ProcessRequest = ProcessRequest()):
    """
    Process pending posters from database.
    
    For posters already in database that need reprocessing or batch processing.
    
    @param request: Process request with optional poster_id
    @return: Processing results
    """
    if _db_pool is None or _processor is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    try:
        # Fetch pending posters (those awaiting any processing)
        async with _db_pool.acquire() as conn:
            if request.poster_id:
                # Process specific poster
                query = """
                    SELECT poster_id, file_path
                    FROM posters
                    WHERE poster_id = $1
                    FOR UPDATE SKIP LOCKED
                """
                rows = await conn.fetch(query, request.poster_id)
            else:
                # Process batch of pending posters
                # Note: In new architecture, there's no 'pending_vision' status
                # We process posters that haven't been through combined pipeline yet
                query = """
                    SELECT poster_id, file_path
                    FROM posters
                    WHERE status IN ('pending', 'failed')
                    ORDER BY processing_date ASC
                    LIMIT $1
                    FOR UPDATE SKIP LOCKED
                """
                rows = await conn.fetch(query, _config.batch_size)
        
        if not rows:
            logger.info("No pending posters to process")
            return {
                "status": "success",
                "processed": 0,
                "message": "No pending posters"
            }
        
        logger.info(f"📦 Processing {len(rows)} poster(s)")
        
        processed_count = 0
        failed_count = 0
        duplicate_count = 0
        
        # Process each poster
        for row in rows:
            poster_id = str(row['poster_id'])
            file_path = row['file_path']
            
            try:
                # Run combined pipeline on existing file
                result = await _processor.process_existing_poster(poster_id, file_path)
                
                if result.accepted:
                    processed_count += 1
                elif result.is_duplicate:
                    duplicate_count += 1
                else:
                    failed_count += 1
                
                logger.info(
                    f"✅ Processed poster_id={poster_id}: "
                    f"accepted={result.accepted}, duplicate={result.is_duplicate}"
                )
                
            except Exception as e:
                logger.error(f"❌ Processing failed for poster_id={poster_id}: {e}", exc_info=True)
                failed_count += 1
                
                # Mark as failed
                async with _db_pool.acquire() as conn:
                    await conn.execute("""
                        UPDATE posters 
                        SET status = 'failed'
                        WHERE poster_id = $1
                    """, poster_id)
        
        return {
            "status": "success",
            "processed": processed_count,
            "duplicates": duplicate_count,
            "failed": failed_count,
            "total": len(rows)
        }
        
    except Exception as e:
        logger.error(f"❌ Batch processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "worker_initialized": _processor is not None,
        "vision_model": _config.vision_model if _config else None,
        "architecture": "combined_detection_vision",
        "version": "2.0.0"
    }


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Combined Detection & Vision Worker API",
        "version": "2.0.0",
        "architecture": "Two-stage pipeline (Detection+Vision, Enrichment)",
        "endpoints": {
            "upload": "POST /upload - Upload new poster image",
            "process": "POST /process - Process pending posters from DB",
            "health": "GET /health"
        },
        "pipeline": [
            "1. Moondream detection & crop",
            "2. SSCD deduplication",
            "3. QR code detection",
            "4. Vision analysis",
            "5. Status → pending_enrichment"
        ]
    }

