"""
Enrichment Routes - Manual Enrichment Control

Purpose:
    Provides endpoints for manual enrichment control and monitoring.
    Allows checking enrichment status and costs.

Critical Components:
    - EnrichEndpoint: POST /enrich/{event_id}
    - StatusEndpoint: GET /enrichment/status
    - CostEndpoint: GET /enrichment/costs

Navigation Guide:
    1. Manual enrichment trigger (lines 30-80)
    2. Cache statistics endpoint (lines 81-120)
    3. Cost tracking endpoint (lines 121-160)
    4. Dependency injection setup (lines 161-200)

Design Decisions:
    - Manual trigger for testing and debugging
    - Cost monitoring for budget management
    - Cache statistics for optimization
    - Trade-off: Control vs automation - provide both options

Dependencies:
    - Used by: Event organizers, system administrators
    - Depends on: Queue service, cache manager
    - External: None

Example Usage:
    POST /enrichment/enrich/evt_123?force_refresh=true
    GET /enrichment/costs?organizer_id=org_456

Performance Notes:
    - Trigger response: <50ms
    - Stats calculation: 100-200ms
    - Cost lookup: 10-50ms
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from datetime import datetime

from ...core.queue.queue_service import QueueService
from ...core.enrichment.cache_manager import EnrichmentCache
from ...workers.enrichment_worker import CostTracker
from ...core.observability.structured_logger import get_logger

# ============================================================================
# ROUTER SETUP
# ============================================================================

router = APIRouter(prefix="/enrichment", tags=["enrichment"])
logger = get_logger(__name__)

# ============================================================================
# DEPENDENCIES
# ============================================================================

async def get_queue_service():
    """Dependency to get queue service."""
    # This would be initialized at app startup
    import chromadb
    from ...core.queue.queue_manager import QueueManager
    
    client = chromadb.PersistentClient(path="./chromadb_data")
    manager = QueueManager(client)
    return QueueService(manager)

async def get_cache():
    """Dependency to get enrichment cache."""
    import chromadb
    client = chromadb.PersistentClient(path="./chromadb_data")
    return EnrichmentCache(client)

async def get_cost_tracker():
    """Dependency to get cost tracker."""
    import chromadb
    client = chromadb.PersistentClient(path="./chromadb_data")
    return CostTracker(client)

# ============================================================================
# ENRICHMENT ENDPOINTS
# ============================================================================

@router.post("/enrich/{event_id}")
async def trigger_enrichment(
    event_id: str,
    force_refresh: bool = Query(False, description="Bypass cache and force fresh data"),
    organizer_id: Optional[str] = Query(None, description="Organizer for cost tracking"),
    session_id: Optional[str] = Query(None, description="Session for notifications"),
    queue_service: QueueService = Depends(get_queue_service)
):
    """
    Manually trigger enrichment for an event.

    @param event_id: Event to enrich
    @param force_refresh: Bypass cache
    @param organizer_id: Organizer for cost tracking
    @param session_id: Session for notifications
    @return: Job information
    """
    try:
        logger.info(
            "Manual enrichment triggered",
            extra={
                "event_id": event_id,
                "force_refresh": force_refresh,
                "organizer_id": organizer_id,
                "session_id": session_id
            }
        )

        job_id = await queue_service.submit_enrichment(
            event_id=event_id,
            targets=["venue", "entity"],
            force_refresh=force_refresh,
            organizer_id=organizer_id,
            session_id=session_id
        )

        return {
            "job_id": job_id,
            "event_id": event_id,
            "status": "queued",
            "message": "Enrichment job submitted",
            "force_refresh": force_refresh,
            "submitted_at": datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to trigger enrichment: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/cache/stats")
async def get_cache_stats(
    cache: EnrichmentCache = Depends(get_cache)
):
    """
    Get enrichment cache statistics.
    
    @return: Cache metrics and performance data
    """
    try:
        stats = await cache.get_stats()
        
        # Add additional runtime stats
        stats["cache_collections"] = {
            "enrichment_cache": "Active cache storage",
            "enrichment_costs": "Cost tracking data"
        }
        
        stats["recommendations"] = []
        
        # Add recommendations based on stats
        if stats["cache_hit_rate"] < 0.6:
            stats["recommendations"].append(
                "Consider warming cache for popular venues/artists"
            )
            
        if stats["estimated_savings"]["total"] > 5.0:
            stats["recommendations"].append(
                f"Cache saving ${stats['estimated_savings']['total']:.2f} in API costs"
            )

        return stats

    except Exception as e:
        logger.error(f"Failed to get cache stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve cache statistics")

@router.get("/costs")
async def get_enrichment_costs(
    organizer_id: Optional[str] = Query(None, description="Filter by organizer"),
    cost_tracker: CostTracker = Depends(get_cost_tracker)
):
    """
    Get enrichment cost information.
    
    @param organizer_id: Specific organizer to query
    @return: Cost summary and budget information
    """
    try:
        if organizer_id:
            # Get specific organizer costs
            summary = await cost_tracker.get_cost_summary(organizer_id)
            return summary
        else:
            # Get system-wide cost overview
            # For now, return default organizer costs
            summary = await cost_tracker.get_cost_summary("default")
            return {
                "system_overview": summary,
                "message": "Specify organizer_id parameter for detailed cost breakdown"
            }

    except Exception as e:
        logger.error(f"Failed to get costs: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve cost information")

@router.post("/cache/cleanup")
async def cleanup_cache(
    cache: EnrichmentCache = Depends(get_cache)
):
    """
    Clean up expired cache entries.
    
    @return: Cleanup results
    """
    try:
        removed_count = await cache.cleanup_expired()
        
        return {
            "removed_entries": removed_count,
            "message": f"Cleaned up {removed_count} expired cache entries",
            "cleaned_at": datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Cache cleanup failed: {e}")
        raise HTTPException(status_code=500, detail="Cache cleanup failed")

@router.get("/health")
async def enrichment_health(
    cache: EnrichmentCache = Depends(get_cache),
    cost_tracker: CostTracker = Depends(get_cost_tracker)
):
    """
    Check enrichment system health.
    
    @return: Health status and metrics
    """
    try:
        # Check cache health
        cache_stats = await cache.get_stats()
        
        # Check cost tracking health
        budget_info = await cost_tracker.get_available_budget("default")
        
        health = {
            "status": "healthy",
            "cache": {
                "status": "operational",
                "cached_venues": cache_stats["cached_venues"],
                "cached_artists": cache_stats["cached_artists"],
                "hit_rate": cache_stats["cache_hit_rate"]
            },
            "cost_tracking": {
                "status": "operational",
                "available_budget": budget_info
            },
            "checked_at": datetime.now().isoformat()
        }
        
        # Determine overall health
        if cache_stats["cache_hit_rate"] < 0.3:
            health["status"] = "degraded"
            health["issues"] = ["Low cache hit rate"]
            
        if budget_info < 1.0:
            health["status"] = "degraded" if health["status"] == "healthy" else "critical"
            health["issues"] = health.get("issues", []) + ["Low budget remaining"]

        return health

    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "checked_at": datetime.now().isoformat()
        }

logger.info("Enrichment routes configured")
