"""
Enrichment Worker FastAPI Service

Purpose:
    HTTP API for enrichment worker triggered by Cloud Tasks.
    Processes pending posters on demand.
"""

import logging
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from apps.enrichment_worker.config import load_config
from apps.enrichment_worker.main import EnrichmentWorker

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
    Process pending posters.
    
    Can be triggered by Cloud Tasks with specific poster_id,
    or processes a batch of pending posters.
    """
    if _worker is None:
        raise HTTPException(status_code=503, detail="Worker not initialized")
    
    try:
        # Process one batch
        processed = await _worker.process_batch()
        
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


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Enrichment Worker API",
        "version": "1.0.0",
        "endpoints": {
            "process": "POST /process",
            "health": "GET /health",
            "admin/update-statuses": "POST /admin/update-statuses"
        }
    }

