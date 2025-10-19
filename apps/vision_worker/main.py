"""
Vision Worker - FastAPI Service for Stage 2

Purpose:
    HTTP API for vision/OCR analysis.
    Processes posters with vision_status='pending_vision'.
    
Workflow:
    1. Fetch pending posters from database
    2. Run vision analysis (OCR + entity extraction)
    3. Store results in vision_analysis table
    4. Update poster status to 'pending_enrichment'
"""

import logging
import sys
from typing import Optional

import asyncpg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from apps.vision_worker.config import load_config
from apps.vision_worker.vision_processor import VisionProcessor

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

# Create FastAPI app
app = FastAPI(
    title="Vision Worker API",
    description="Stage 2: Vision analysis and OCR for event posters",
    version="1.0.0"
)

# Global state
_db_pool: Optional[asyncpg.Pool] = None
_processor: Optional[VisionProcessor] = None
_config = None


@app.on_event("startup")
async def startup():
    """Initialize vision worker on startup."""
    global _db_pool, _processor, _config
    
    logger.info("🚀 Initializing vision worker...")
    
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
    
    # Initialize vision processor
    logger.info("🔧 Initializing vision processor...")
    _processor = VisionProcessor(
        vision_model=_config.vision_model,
        vision_api_key=_config.vision_api_key
    )
    
    logger.info("✅ Vision worker ready")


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


@app.post("/process")
async def process_posters(request: ProcessRequest = ProcessRequest()):
    """
    Process pending posters for vision analysis.
    
    Can be triggered with specific poster_id or processes a batch of pending posters.
    
    @param request: Process request with optional poster_id
    @type request: ProcessRequest
    @return: Processing results
    @rtype: dict
    """
    if _db_pool is None or _processor is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    try:
        # Fetch pending posters
        async with _db_pool.acquire() as conn:
            if request.poster_id:
                # Process specific poster
                query = """
                    SELECT poster_id, file_path
                    FROM posters
                    WHERE poster_id = $1 AND vision_status = 'pending_vision'
                    FOR UPDATE SKIP LOCKED
                """
                rows = await conn.fetch(query, request.poster_id)
            else:
                # Process batch
                query = """
                    SELECT poster_id, file_path
                    FROM posters
                    WHERE vision_status = 'pending_vision'
                    ORDER BY processing_date ASC
                    LIMIT $1
                    FOR UPDATE SKIP LOCKED
                """
                rows = await conn.fetch(query, _config.batch_size)
        
        if not rows:
            logger.info("No pending posters for vision analysis")
            return {
                "status": "success",
                "processed": 0,
                "message": "No pending posters"
            }
        
        logger.info(f"📦 Processing {len(rows)} poster(s) for vision analysis")
        
        processed_count = 0
        failed_count = 0
        
        # Process each poster
        for row in rows:
            poster_id = str(row['poster_id'])
            gcs_path = row['file_path']
            
            try:
                # Run vision analysis
                vision_result = await _processor.process(poster_id, _db_pool, gcs_path)
                
                # Store results
                await _processor.store_vision_result(poster_id, vision_result, _db_pool)
                
                processed_count += 1
                logger.info(f"✅ Vision analysis complete for poster_id={poster_id}")
                
            except Exception as e:
                logger.error(f"❌ Vision analysis failed for poster_id={poster_id}: {e}", exc_info=True)
                failed_count += 1
                
                # Mark as failed
                async with _db_pool.acquire() as conn:
                    await conn.execute("""
                        UPDATE posters 
                        SET vision_status = 'vision_failed'
                        WHERE poster_id = $1
                    """, poster_id)
        
        return {
            "status": "success",
            "processed": processed_count,
            "failed": failed_count,
            "total": len(rows)
        }
        
    except Exception as e:
        logger.error(f"❌ Processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "worker_initialized": _processor is not None,
        "vision_model": _config.vision_model if _config else None
    }


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Vision Worker API",
        "version": "1.0.0",
        "stage": "2 of 3",
        "endpoints": {
            "process": "POST /process",
            "health": "GET /health"
        }
    }

