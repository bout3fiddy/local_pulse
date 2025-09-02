"""Job management endpoints for async operations.

@module: jobs
@requires: fastapi
"""

from fastapi import APIRouter, Request, HTTPException, Query, Depends
from fastapi.responses import JSONResponse
from typing import Optional, List, Dict, Any
import logging
from datetime import datetime

from ....core.jobs import JobManager, JobStatus, Job

logger = logging.getLogger(__name__)

# Router setup
router = APIRouter(tags=["jobs"])

# Job manager instance
job_manager = JobManager()


# Import job handlers from services layer
from ....services.handlers import process_poster_upload, process_chat_message, process_context_enrichment


# Register handlers on module load
job_manager.register_handler("poster_upload", process_poster_upload)
job_manager.register_handler("chat_message", process_chat_message)
job_manager.register_handler("context_enrichment", process_context_enrichment)
logger.info("Registered all job handlers: poster_upload, chat_message, context_enrichment")


@router.get("/", response_model=List[Dict[str, Any]])
async def list_jobs(
    request: Request,
    status: Optional[str] = Query(None),
    job_type: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500)
):
    """List jobs with optional filtering.
    
    @param request: FastAPI request
    @type request: Request
    @param status: Filter by status
    @type status: Optional[str]
    @param job_type: Filter by type
    @type job_type: Optional[str]
    @param limit: Maximum results
    @type limit: int
    @return: List of jobs
    @rtype: List[Dict[str, Any]]
    """
    # Parse status if provided
    job_status = None
    if status:
        try:
            job_status = JobStatus(status)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status: {status}"
            )
    
    # Get jobs from manager
    jobs = await job_manager.list_jobs(
        status=job_status,
        job_type=job_type,
        limit=limit
    )
    
    # Convert to dict format
    return [job.to_dict() for job in jobs]


@router.get("/{job_id}", response_model=Dict[str, Any])
async def get_job(request: Request, job_id: str):
    """Get job details by ID.
    
    @param request: FastAPI request
    @type request: Request
    @param job_id: Job identifier
    @type job_id: str
    @return: Job details
    @rtype: Dict[str, Any]
    """
    # Simple job ID validation (check if it's a valid UUID format)
    import re
    uuid_pattern = re.compile(r'^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$', re.IGNORECASE)
    if not uuid_pattern.match(job_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid job ID format"
        )
    
    # Get job from manager
    job = await job_manager.get_job(job_id)
    
    if not job:
        raise HTTPException(
            status_code=404,
            detail="Job not found"
        )
    
    return job.to_dict()


@router.post("/", response_model=Dict[str, str])
async def create_job(
    request: Request,
    job_type: str,
    data: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None
):
    """Create a new job.
    
    @param request: FastAPI request
    @type request: Request
    @param job_type: Type of job to create
    @type job_type: str
    @param data: Job input data
    @type data: Optional[Dict[str, Any]]
    @param metadata: Additional metadata
    @type metadata: Optional[Dict[str, Any]]
    @return: Job creation response
    @rtype: Dict[str, str]
    """
    # Validate job type
    if job_type not in job_manager.handlers:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown job type: {job_type}"
        )
    
    # Create job
    job_id = await job_manager.create_job(
        job_type=job_type,
        data=data,
        metadata=metadata
    )
    
    logger.info(
        "Created job %s of type %s via API",
        job_id,
        job_type
    )
    
    return {
        "job_id": job_id,
        "status": "created",
        "message": f"Job {job_id} created successfully"
    }


@router.delete("/{job_id}", response_model=Dict[str, str])
async def cancel_job(request: Request, job_id: str):
    """Cancel a running job.
    
    @param request: FastAPI request
    @type request: Request
    @param job_id: Job identifier
    @type job_id: str
    @return: Cancellation response
    @rtype: Dict[str, str]
    """
    # Simple job ID validation (check if it's a valid UUID format)
    import re
    uuid_pattern = re.compile(r'^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$', re.IGNORECASE)
    if not uuid_pattern.match(job_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid job ID format"
        )
    
    # Cancel job
    cancelled = await job_manager.cancel_job(job_id)
    
    if cancelled:
        return {
            "job_id": job_id,
            "status": "cancelled",
            "message": f"Job {job_id} cancelled successfully"
        }
    else:
        raise HTTPException(
            status_code=404,
            detail="Job not found or already completed"
        )


@router.get("/stats/summary", response_model=Dict[str, Any])
async def get_job_stats(request: Request):
    """Get job manager statistics.
    
    @param request: FastAPI request
    @type request: Request
    @return: Job statistics
    @rtype: Dict[str, Any]
    """
    stats = job_manager.get_stats()
    
    # Get job counts by status
    all_jobs = await job_manager.list_jobs(limit=1000)
    status_counts = {}
    type_counts = {}
    
    for job in all_jobs:
        # Count by status
        status_key = job.status.value
        status_counts[status_key] = status_counts.get(status_key, 0) + 1
        
        # Count by type
        type_counts[job.type] = type_counts.get(job.type, 0) + 1
    
    return {
        "manager_stats": stats,
        "job_counts": {
            "by_status": status_counts,
            "by_type": type_counts,
            "total": len(all_jobs)
        },
        "timestamp": datetime.now().isoformat()
    }


@router.post("/cleanup", response_model=Dict[str, Any])
async def cleanup_old_jobs(
    request: Request,
    days: int = Query(7, ge=1, le=30)
):
    """Clean up old completed jobs.
    
    @param request: FastAPI request
    @type request: Request
    @param days: Days to keep jobs
    @type days: int
    @return: Cleanup result
    @rtype: Dict[str, Any]
    """
    deleted_count = await job_manager.cleanup_old_jobs(days)
    
    logger.info(
        "Cleaned up %d jobs older than %d days",
        deleted_count,
        days
    )
    
    return {
        "deleted_count": deleted_count,
        "days": days,
        "message": f"Cleaned up {deleted_count} jobs older than {days} days"
    }
