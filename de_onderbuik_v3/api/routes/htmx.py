"""HTMX endpoints for dynamic interactions.

@module: htmx
@requires: fastapi
"""

from fastapi import APIRouter, Request, Form, UploadFile, File, BackgroundTasks, Depends, Query
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from pathlib import Path
import uuid
import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from ...interfaces.web.security import sanitize_user_input, sanitize_content
from ...interfaces.web.components.forms import FormHandler, FormValidator
from ...interfaces.web.components.helpers import UIHelpers
from ...core.jobs import JobManager, JobStatus
from ...ai.graphs.ingestion import IngestionGraph

logger = logging.getLogger(__name__)

# Router setup
router = APIRouter(tags=["htmx"])

# Template setup
template_dir = Path(__file__).parent.parent.parent / "interfaces" / "web" / "templates"
templates = Jinja2Templates(directory=str(template_dir))

# Register custom filters
from ...interfaces.web.components.filters import TemplateFilters
TemplateFilters.register_filters(templates.env)

# Job manager (singleton)
job_manager = JobManager()

# Import and register job handlers
from ..routes.jobs import process_poster_upload, process_chat_message, process_context_enrichment

# Register handlers on module load
job_manager.register_handler("poster_upload", process_poster_upload)
job_manager.register_handler("chat_message", process_chat_message)
job_manager.register_handler("context_enrichment", process_context_enrichment)


@router.post("/upload-poster", response_class=HTMLResponse)
async def upload_poster(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """Handle poster upload with async processing.
    
    @param request: FastAPI request
    @type request: Request
    @param background_tasks: Background task runner
    @type background_tasks: BackgroundTasks
    @param file: Uploaded file
    @type file: UploadFile
    @return: Processing status partial
    @rtype: HTMLResponse
    """
    try:
        # Validate and process file
        file_data = await FormHandler.process_upload(file)
        
        # Log detailed upload information
        logger.info(
            "📸 Processing poster upload: filename=%s, size=%d bytes, type=%s",
            file_data["filename"],
            file_data["size"],
            file_data["content_type"]
        )
        
        # Create job for processing - pass file_data as the data parameter
        job_id = await job_manager.create_job(
            job_type="poster_upload",
            data=file_data,  # This will be stored as input_data in metadata
            metadata={
                "filename": file_data["filename"],
                "content_type": file_data["content_type"],
                "size": file_data["size"],
                "uploaded_at": datetime.now().isoformat()
            }
        )
        
        logger.info(
            "Created upload job %s for file %s",
            job_id,
            file_data["filename"]
        )
        
        # Return processing partial with polling
        return templates.TemplateResponse(
            "partials/processing_job.html",
            {
                "request": request,
                "job_id": job_id,
                "job_type": "poster_upload",
                "progress": 0
            }
        )
        
    except Exception as e:
        logger.error("Upload failed: %s", str(e))
        return templates.TemplateResponse(
            "partials/job_error.html",
            {
                "request": request,
                "error": sanitize_content(str(e))
            }
        )


@router.get("/job-status/{job_id}", response_class=HTMLResponse)
async def check_job_status(request: Request, job_id: str):
    """Check status of async job.
    
    @param request: FastAPI request
    @type request: Request
    @param job_id: Job identifier
    @type job_id: str
    @return: Job status partial
    @rtype: HTMLResponse
    """
    # Validate job ID
    if not FormValidator.validate_session_id(job_id):
        return templates.TemplateResponse(
            "partials/job_error.html",
            {
                "request": request,
                "error": "Invalid job ID"
            }
        )
    
    # Get job from manager
    job = await job_manager.get_job(job_id)
    
    if not job:
        return templates.TemplateResponse(
            "partials/job_error.html",
            {
                "request": request,
                "error": "Job not found"
            }
        )
    
    # Return appropriate partial based on status
    if job.status == JobStatus.PROCESSING:
        return templates.TemplateResponse(
            "partials/processing_job.html",
            {
                "request": request,
                "job_id": job_id,
                "job_type": job.type,
                "progress": job.progress
            }
        )
    
    elif job.status == JobStatus.COMPLETE:
        # Return result partial based on job type
        if job.type == "poster_upload":
            return templates.TemplateResponse(
                "partials/upload_result.html",
                {
                    "request": request,
                    "context": job.result.get("context", ""),
                    "metadata": job.result.get("metadata", {}),
                    "processing_time": job.result.get("processing_time_ms", 0),
                    "context_id": job.result.get("context_id", "")
                }
            )
        else:
            return templates.TemplateResponse(
                "partials/generic_result.html",
                {
                    "request": request,
                    "result": job.result
                }
            )
    
    elif job.status == JobStatus.ERROR:
        return templates.TemplateResponse(
            "partials/job_error.html",
            {
                "request": request,
                "error": sanitize_content(job.error or "Unknown error")
            }
        )
    
    else:  # PENDING or CANCELLED
        return templates.TemplateResponse(
            "partials/job_status.html",
            {
                "request": request,
                "status": job.status.value
            }
        )


@router.post("/chat/send", response_class=HTMLResponse)
async def send_chat_message(
    request: Request,
    message: str = Form(...),
    session_id: Optional[str] = Form(None)
):
    """Send chat message and initiate streaming.
    
    @param request: FastAPI request
    @type request: Request
    @param message: Chat message
    @type message: str
    @param session_id: Session identifier
    @type session_id: Optional[str]
    @return: Chat message partial or redirect
    @rtype: HTMLResponse
    """
    # Sanitize message
    message = sanitize_user_input(message, max_length=1000)
    
    if not message:
        return HTMLResponse("")
    
    # Generate session ID if not provided
    if not session_id:
        session_id = UIHelpers.generate_session_id()
    
    # Create job for chat processing
    job_id = await job_manager.create_job(
        job_type="chat_message",
        data={"message": message, "session_id": session_id},
        metadata={"timestamp": datetime.now().isoformat()}
    )
    
    # Return user message partial and streaming trigger
    response = templates.TemplateResponse(
        "partials/chat_message.html",
        {
            "request": request,
            "role": "user",
            "content": message,
            "message_id": f"msg_{uuid.uuid4().hex[:8]}"
        }
    )
    
    # Add header to trigger SSE connection
    response.headers["HX-Trigger"] = f'{{"startStream": "{job_id}"}}'
    
    return response


@router.get("/search-suggestions")
async def search_suggestions(
    request: Request,
    query: str = Query(...),
    limit: int = Query(5, ge=1, le=10)
):
    """Get search suggestions for autocomplete.
    
    @param request: FastAPI request
    @type request: Request
    @param query: Search query
    @type query: str
    @param limit: Maximum suggestions
    @type limit: int
    @return: Suggestions partial
    @rtype: HTMLResponse
    """
    # Sanitize query
    query = sanitize_user_input(query, max_length=100)
    
    if len(query) < 2:
        return HTMLResponse("")
    
    # Mock suggestions for now
    suggestions = [
        f"{query} jazz",
        f"{query} art",
        f"{query} theater",
        f"{query} underground",
        f"{query} experimental"
    ][:limit]
    
    return templates.TemplateResponse(
        "partials/suggestions.html",
        {
            "request": request,
            "suggestions": suggestions
        }
    )


@router.post("/context/{context_id}/enrich", response_class=HTMLResponse)
async def enrich_context(
    request: Request,
    context_id: str,
    background_tasks: BackgroundTasks
):
    """Enrich event context with additional data.
    
    @param request: FastAPI request
    @type request: Request
    @param context_id: Context identifier
    @type context_id: str
    @param background_tasks: Background task runner
    @type background_tasks: BackgroundTasks
    @return: Processing status partial
    @rtype: HTMLResponse
    """
    # Validate context ID
    if not FormValidator.validate_session_id(context_id):
        return templates.TemplateResponse(
            "partials/job_error.html",
            {
                "request": request,
                "error": "Invalid context ID"
            }
        )
    
    # Create enrichment job
    job_id = await job_manager.create_job(
        job_type="context_enrichment",
        data={"context_id": context_id},
        metadata={"requested_at": datetime.now().isoformat()}
    )
    
    return templates.TemplateResponse(
        "partials/processing_job.html",
        {
            "request": request,
            "job_id": job_id,
            "job_type": "context_enrichment",
            "progress": 0
        }
    )


@router.get("/modal/{modal_type}/{item_id}", response_class=HTMLResponse)
async def get_modal_content(
    request: Request,
    modal_type: str,
    item_id: str
):
    """Get content for modal display.
    
    @param request: FastAPI request
    @type request: Request
    @param modal_type: Type of modal content
    @type modal_type: str
    @param item_id: Item identifier
    @type item_id: str
    @return: Modal content partial
    @rtype: HTMLResponse
    """
    # Sanitize inputs
    modal_type = sanitize_user_input(modal_type, max_length=20)
    item_id = sanitize_user_input(item_id, max_length=50)
    
    # Get content based on type
    if modal_type == "event":
        # Mock event details
        content = {
            "title": "Event Details",
            "data": {
                "id": item_id,
                "name": "Underground Jazz Night",
                "description": "An evening of experimental jazz...",
                "venue": "The Hidden Cellar",
                "date": "2024-02-15 20:00"
            }
        }
    elif modal_type == "context":
        content = {
            "title": "Context Details",
            "data": {
                "id": item_id,
                "extracted_text": "Sample context text...",
                "confidence": 0.95
            }
        }
    else:
        content = {
            "title": "Not Found",
            "data": {"error": "Content not found"}
        }
    
    return templates.TemplateResponse(
        "partials/modal_content.html",
        {
            "request": request,
            "content": content
        }
    )


@router.post("/filter/apply", response_class=HTMLResponse)
async def apply_filters(
    request: Request,
    city: Optional[str] = Form(None),
    date_from: Optional[str] = Form(None),
    date_to: Optional[str] = Form(None),
    event_type: Optional[str] = Form(None),
    price_max: Optional[float] = Form(None)
):
    """Apply search filters and return results.
    
    @param request: FastAPI request
    @type request: Request
    @param city: City filter
    @type city: Optional[str]
    @param date_from: Start date filter
    @type date_from: Optional[str]
    @param date_to: End date filter
    @type date_to: Optional[str]
    @param event_type: Event type filter
    @type event_type: Optional[str]
    @param price_max: Maximum price filter
    @type price_max: Optional[float]
    @return: Filtered results partial
    @rtype: HTMLResponse
    """
    # Process form data
    search_form = FormHandler.process_search(
        query=None,
        city=city,
        date_from=date_from,
        date_to=date_to,
        event_type=event_type,
        price_max=price_max
    )
    
    # Mock filtered events
    events = [
        {
            "id": "evt_003",
            "name": "Filtered Event",
            "date": "2024-02-20",
            "venue": "Test Venue",
            "city": search_form.city or "Amsterdam",
            "type": search_form.event_type or "music",
            "price": min(search_form.price_max or 100, 50)
        }
    ]
    
    return templates.TemplateResponse(
        "partials/event_list.html",
        {
            "request": request,
            "events": events,
            "filters": search_form.dict()
        }
    )


@router.delete("/job/{job_id}/cancel", response_class=HTMLResponse)
async def cancel_job(request: Request, job_id: str):
    """Cancel a running job.
    
    @param request: FastAPI request
    @type request: Request
    @param job_id: Job identifier
    @type job_id: str
    @return: Cancellation status
    @rtype: HTMLResponse
    """
    # Validate job ID
    if not FormValidator.validate_session_id(job_id):
        return HTMLResponse("Invalid job ID", status_code=400)
    
    # Cancel job
    cancelled = await job_manager.cancel_job(job_id)
    
    if cancelled:
        return HTMLResponse("Job cancelled", status_code=200)
    else:
        return HTMLResponse("Job not found or already completed", status_code=404)
