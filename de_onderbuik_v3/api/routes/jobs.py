"""Job management endpoints for async operations.

@module: jobs
@requires: fastapi
"""

from fastapi import APIRouter, Request, HTTPException, Query, Depends
from fastapi.responses import JSONResponse
from typing import Optional, List, Dict, Any
import logging
from datetime import datetime

from ...core.jobs import JobManager, JobStatus, Job
from ...interfaces.web.components.forms import FormValidator

logger = logging.getLogger(__name__)

# Router setup
router = APIRouter(tags=["jobs"])

# Job manager instance
job_manager = JobManager()


# Job handler implementations
async def process_poster_upload(data: Dict[str, Any], update_progress):
    """Handler for poster upload jobs.
    
    @param data: Upload data
    @type data: Dict[str, Any]
    @param update_progress: Progress callback
    @type update_progress: Callable
    @return: Processing result
    @rtype: Dict[str, Any]
    """
    from de_onderbuik_v3.ai.graphs.ingestion import IngestionGraph
    import base64
    
    logger.info("🎯 Starting poster upload processing")
    logger.debug(f"Input data keys: {list(data.keys()) if data else 'None'}")
    
    try:
        await update_progress(10)
        
        # Initialize ingestion graph
        logger.info("📊 Initializing ingestion graph...")
        ingestion_graph = IngestionGraph()
        
        # Get image data from the 'content' field
        image_data = data.get('content')
        if not image_data:
            logger.error("❌ No image data provided in job data")
            logger.debug(f"Available data fields: {list(data.keys()) if data else 'None'}")
            return {
                "error": "No image data provided",
                "context": None,
                "metadata": {}
            }
        
        logger.info(f"📷 Processing image data (size: {len(str(image_data)) if image_data else 0} bytes)")
        await update_progress(30)
        
        # Decode base64 image if needed
        if isinstance(image_data, str):
            # Remove data URL prefix if present
            if image_data.startswith('data:'):
                image_data = image_data.split(',')[1]
            image_bytes = base64.b64decode(image_data)
        else:
            image_bytes = image_data
        
        await update_progress(50)
        
        # Process through ingestion graph
        logger.info("🔄 Processing image through ingestion graph...")
        result = await ingestion_graph.process(
            image_bytes=image_bytes,
            source_type="poster",
            user_id=data.get('user_id')
        )
        
        logger.info(f"✅ Ingestion complete: success={result.success}")
        logger.debug(f"Extracted context: {result.narrative_context[:200] if result.narrative_context else 'None'}...")
        
        await update_progress(80)
        
        # Format response
        response = {
            "context": result.narrative_context,
            "metadata": result.extracted_metadata or {},
            "processing_time_ms": result.processing_time_ms,
            "context_id": result.context_document_id,
            "is_duplicate": result.is_duplicate,
            "similarity_score": result.similarity_score
        }
        
        logger.info(f"📦 Response prepared with context_id: {response.get('context_id')}")
        
        # Add enrichment job info if created
        if result.enrichment_job_id:
            response["enrichment_job_id"] = result.enrichment_job_id
        
        await update_progress(100)
        return response
        
    except Exception as e:
        logger.error(f"Error processing poster upload: {str(e)}")
        return {
            "error": str(e),
            "context": None,
            "metadata": {}
        }


async def process_chat_message(data: Dict[str, Any], update_progress):
    """Handler for chat message jobs.
    
    @param data: Chat data
    @type data: Dict[str, Any]
    @param update_progress: Progress callback
    @type update_progress: Callable
    @return: Chat response
    @rtype: Dict[str, Any]
    """
    from de_onderbuik_v3.ai.graphs.conversation import ConversationGraph
    from de_onderbuik_v3.services.session_manager import SessionManager
    import asyncio
    
    try:
        await update_progress(10)
        
        # Initialize services
        conversation_graph = ConversationGraph()
        session_manager = SessionManager()
        
        # Get message and session info
        message = data.get('message', '')
        session_id = data.get('session_id', '')
        user_id = data.get('user_id')
        
        if not message:
            return {
                "response": "I didn't receive a message. Could you please try again?",
                "citations": [],
                "suggestions": []
            }
        
        await update_progress(30)
        
        # Load session history
        session = await session_manager.load_session(session_id, user_id)
        
        await update_progress(50)
        
        # Process through conversation graph
        result = await conversation_graph.process(
            query=message,
            session_id=session_id,
            user_id=user_id,
            conversation_history=session.messages
        )
        
        await update_progress(80)
        
        # Update session with new conversation
        if result.get("response") and not result.get("error"):
            await session_manager.update_session(
                session_id=session_id,
                query=message,
                response=result["response"],
                context_used=result.get("assembled_context", ""),
                metadata={
                    "citations": len(result.get("citations", [])),
                    "tokens_used": result.get("tokens_used", 0)
                }
            )
        
        await update_progress(100)
        
        # Return formatted response
        return {
            "response": result.get("response", "I encountered an issue processing your message."),
            "citations": result.get("citations", []),
            "suggestions": result.get("follow_up_suggestions", [])
        }
        
    except Exception as e:
        logger.error(f"Error processing chat message: {str(e)}")
        return {
            "response": f"I encountered an error: {str(e)}",
            "citations": [],
            "suggestions": ["Try asking about events", "Upload a poster to analyze"]
        }


async def process_context_enrichment(data: Dict[str, Any], update_progress):
    """Handler for context enrichment jobs.
    
    @param data: Context data
    @type data: Dict[str, Any]
    @param update_progress: Progress callback
    @type update_progress: Callable
    @return: Enriched context
    @rtype: Dict[str, Any]
    """
    import asyncio
    
    for progress in [20, 40, 60, 80]:
        await update_progress(progress)
        await asyncio.sleep(0.5)
    
    # Mock enriched data
    result = {
        "context_id": data.get("context_id"),
        "enriched_data": {
            "venue_details": {
                "capacity": 200,
                "location": "City Center",
                "rating": 4.5
            },
            "artist_info": {
                "genre": "Jazz",
                "popularity": "Underground"
            }
        }
    }
    
    await update_progress(100)
    return result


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
    # Validate job ID format
    if not FormValidator.validate_session_id(job_id):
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
    # Validate job ID
    if not FormValidator.validate_session_id(job_id):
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
