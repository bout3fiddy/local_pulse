"""
Enrichment Worker FastAPI Service

Purpose:
    HTTP API for enrichment worker triggered by Cloud Tasks.
    Processes pending posters on demand.
"""

import logging
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from apps.enrichment.config import load_config
from apps.enrichment.main import EnrichmentWorker

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Create FastAPI app
app = FastAPI(
    title="Enrichment Worker API",
    description="Background worker for poster enrichment triggered by Cloud Tasks",
    version="1.0.0"
)

# Global worker instance
_worker: Optional[EnrichmentWorker] = None


@app.on_event("startup")
async def startup():
    """Initialize worker on startup."""
    global _worker
    
    logger.info("🚀 Initializing enrichment worker...")
    config = load_config()
    _worker = EnrichmentWorker(config)
    await _worker.initialize()
    logger.info("✅ Enrichment worker ready")


@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    global _worker
    if _worker:
        await _worker.shutdown()


class ProcessRequest(BaseModel):
    """Request model for process endpoint."""
    poster_id: Optional[str] = None  # Optional - processes any pending if not specified


@app.post("/process")
async def process_posters(request: ProcessRequest = ProcessRequest()):
    """
    Process pending posters for enrichment (Stage 3).
    
    NEW: Uses pre-computed vision data from vision_analysis table.
    Can be triggered by Cloud Tasks with specific poster_id,
    or processes a batch of pending posters.
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    try:
        # Always use three-stage enrichment with pre-computed vision data
        logger.info("Using three-stage enrichment (with pre-computed vision data)")
        from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
        
        enricher = EnrichmentWithVision(_worker.db_pool)
        
        # Fetch posters with pending_enrichment status and completed vision
        async with _worker.db_pool.acquire() as conn:
            posters = await conn.fetch("""
                SELECT p.poster_id
                FROM posters p
                JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status = 'pending_enrichment'
                ORDER BY p.processing_date ASC
                LIMIT $1
                FOR UPDATE SKIP LOCKED
            """, _worker.config.batch_size)
        
        processed = 0
        for poster_row in posters:
            poster_id = str(poster_row['poster_id'])
            success, enrichment_data, error = await enricher.enrich_poster(poster_id)
            
            if success and enrichment_data:
                await enricher.store_enrichment_results(poster_id, enrichment_data)
                _worker.stats['successful'] += 1
                processed += 1
            else:
                _worker.stats['failed'] += 1
                await _worker.mark_failed(poster_id, error or "Unknown error")
        
        return {
            "status": "success",
            "processed": processed,
            "stats": {
                "successful": _worker.stats['successful'],
                "failed": _worker.stats['failed']
            }
        }
            
    except Exception as e:
        logger.error(f"❌ Processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "worker_initialized": _worker is not None
    }


@app.post("/admin/update-statuses")
async def update_statuses():
    """
    Admin endpoint to update all non-enriched posters to pending_enrichment status.
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    try:
        async with _worker.db_pool.acquire() as conn:
            # Update all posters that aren't enriched to pending_enrichment
            result = await conn.execute("""
                UPDATE posters 
                SET status = 'pending_enrichment'
                WHERE status != 'enriched' OR status IS NULL
            """)
            
            # Count pending
            count = await conn.fetchval("""
                SELECT COUNT(*) FROM posters WHERE status = 'pending_enrichment'
            """)
            
            return {
                "status": "success",
                "updated": result.split()[-1] if result else "0",
                "total_pending": count
            }
    except Exception as e:
        logger.error(f"❌ Status update failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/pubsub-push")
async def pubsub_push_handler(request: Request):
    """
    Handle Pub/Sub push subscription messages.
    
    This endpoint is called automatically by Pub/Sub when a message is published.
    Message format: {'message': {'attributes': {'poster_id': '<uuid>'}}}
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    try:
        body = await request.json()
        
        # Extract poster_id from Pub/Sub message attributes
        poster_id = body.get('message', {}).get('attributes', {}).get('poster_id')
        
        if not poster_id:
            logger.warning("⚠️  Pub/Sub message missing poster_id attribute")
            return {"status": "ignored", "reason": "missing_poster_id"}
        
        logger.info(f"📨 Received Pub/Sub message for poster_id={poster_id}")
        
        # Process this specific poster
        from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
        enricher = EnrichmentWithVision(_worker.db_pool)
        
        success, enrichment_data, error = await enricher.enrich_poster(poster_id)
        
        if success and enrichment_data:
            await enricher.store_enrichment_results(poster_id, enrichment_data)
            _worker.stats['successful'] += 1
            logger.info(f"✅ Pub/Sub triggered enrichment completed: {poster_id}")
            return {"status": "success", "poster_id": poster_id}
        else:
            _worker.stats['failed'] += 1
            await _worker.mark_failed(poster_id, error or "Unknown error")
            logger.error(f"❌ Pub/Sub triggered enrichment failed: {poster_id}")
            return {"status": "failed", "poster_id": poster_id, "error": error}
            
    except Exception as e:
        logger.error(f"❌ Pub/Sub handler error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Enrichment Worker API",
        "version": "1.0.0",
        "triggers": ["pubsub_push", "manual_process_api"],
        "endpoints": {
            "pubsub-push": "POST /pubsub-push (auto-triggered by Pub/Sub)",
            "process": "POST /process (manual batch trigger)",
            "health": "GET /health",
            "admin/update-statuses": "POST /admin/update-statuses"
        }
    }

