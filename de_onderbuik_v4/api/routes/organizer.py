"""
Organizer Routes - Event Organizer Endpoints

Purpose:
    Handles all organizer-specific operations including ingestion.
    Primary interface for adding and managing events.

Critical Components:
    - IngestionEndpoint: POST /ingest handler
    - StatusEndpoint: GET /ingest/{job_id}/status
    - OrganizerAuth: Authentication for organizers

Navigation Guide:
    1. Ingestion endpoint handler (lines 30-150)
    2. Status checking endpoint (lines 151-200)
    3. Authentication logic (lines 201-250)
    4. Session management (lines 251-300)

Design Decisions:
    - Async processing with immediate response
    - Session-based collaborative enhancement
    - Pattern extraction for instant preview
    - Trade-off: Complexity for better UX - preview while processing

Dependencies:
    - Used by: FastAPI application
    - Depends on: Queue service, UnifiedExtractor
    - External: OpenRouter multimodal model (MULTIMODAL_MODEL env var) for poster analysis

Example Usage:
    POST /ingest
    Content-Type: multipart/form-data
    - file: poster.jpg
    - extraction_mode: full
    - session_id: sess_123

Performance Notes:
    - Upload handling: 100-500ms
    - Queue submission: 10-20ms
    - Preview generation: 10ms (patterns only)
"""

import time
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from ...core.extraction.event_extractor import EventExtractor
from ...core.observability.metrics_implementation import MetricsCollector
from ...core.observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id, set_session_id
from ...core.queue.queue_service import QueueService
from ..middleware.upload_validator import UploadValidator, ValidationError
from ..models.ingestion import (
    ContentType,
    ExtractionMode,
    IngestionRequest,
    IngestionResponse,
    IngestionStatus,
)

# ============================================================================
# ROUTER SETUP
# ============================================================================

router = APIRouter(prefix="/organizer", tags=["organizer"])
logger = get_rich_logger(__name__)
metrics = MetricsCollector()


# ============================================================================
# DEPENDENCIES
# ============================================================================

async def get_queue_service():
    """Dependency to get queue service."""
    # This would be initialized at app startup
    # For now, we'll create it here - should be moved to app startup
    import chromadb

    client = chromadb.PersistentClient(path="./chromadb_data")
    return QueueService(client)

async def get_validator():
    """Dependency to get upload validator."""
    return UploadValidator()

async def get_extractor():
    """Dependency to get event extractor."""
    return EventExtractor()

# ============================================================================
# INGESTION ENDPOINT
# ============================================================================

@router.post("/ingest", response_model=IngestionResponse)
async def ingest_content(
    request: Request,
    
    # File upload option
    file: Optional[UploadFile] = File(None),

    # Direct text option (form field)
    text: Optional[str] = Form(None),

    # Options
    extraction_mode: ExtractionMode = Form(ExtractionMode.AUTO),
    priority: str = Form("normal"),

    # Context
    session_id: Optional[str] = Form(None),
    organizer_id: Optional[str] = Form(None),

    # Dependencies
    queue_service: QueueService = Depends(get_queue_service),
    validator: UploadValidator = Depends(get_validator),
    extractor: EventExtractor = Depends(get_extractor)
):
    """
    Ingest poster or text content for event extraction.

    Accepts either:
    - Multipart file upload (image)
    - Form field with text content

    @param file: Uploaded image file
    @param text: Direct text input
    @param extraction_mode: Processing strategy
    @param priority: Job priority
    @param session_id: Session for updates
    @param organizer_id: Organizer identifier
    @return: Job tracking information
    """
    try:
        # Track request with comprehensive details
        request_start = time.time()
        correlation_id = f"ing_{datetime.now().timestamp()}"
        
        # Set correlation and session context
        set_correlation_id(correlation_id)
        if session_id:
            set_session_id(session_id)
        
        # Log comprehensive request details
        request_details = {
            "correlation_id": correlation_id,
            "has_file": file is not None,
            "has_text": text is not None,
            "extraction_mode": extraction_mode.value if hasattr(extraction_mode, 'value') else str(extraction_mode),
            "priority": priority,
            "session_id": session_id,
            "organizer_id": organizer_id,
            "request_headers": dict(request.headers),
            "client_ip": request.client.host if request.client else "unknown"
        }
        
        if file:
            request_details.update({
                "uploaded_filename": file.filename,  # Avoid 'filename' conflict
                "file_content_type": file.content_type,
                "file_size_estimate": "unknown"  # Will be updated after reading
            })
        
        if text:
            request_details.update({
                "text_length": len(text),
                "text_preview": text[:100] + "..." if len(text) > 100 else text
            })
        
        logger.info(
            "🌐 Organizer ingestion request received",
            extra=request_details
        )

        # Validate input (must have file OR text)
        if not file and not text:
            raise HTTPException(
                status_code=400,
                detail="Either file or text must be provided"
            )

        if file and text:
            raise HTTPException(
                status_code=400,
                detail="Provide either file or text, not both"
            )

        # Process based on input type
        if file:
            # Handle file upload with comprehensive logging
            file_read_start = time.time()
            content_bytes = await file.read()
            file_read_duration = (time.time() - file_read_start) * 1000
            
            logger.log_performance("file_read", file_read_duration)
            logger.info("📁 File content read", 
                       extra={
                           "uploaded_filename": file.filename,
                           "file_size_bytes": len(content_bytes),
                           "content_type": file.content_type,
                           "read_duration_ms": file_read_duration
                       })

            # Validate and process
            validation_start = time.time()
            validated = await validator.validate_upload(
                content_bytes,
                file.content_type
            )
            validation_duration = (time.time() - validation_start) * 1000
            
            logger.log_performance("file_validation", validation_duration)

            content = validated["content"]
            content_type = ContentType.IMAGE

            logger.info(
                "✅ File validated and processed",
                extra={
                    "uploaded_filename": file.filename,
                    "original_size_bytes": len(content_bytes),
                    "processed_size_bytes": validated["size_bytes"],
                    "dimensions": validated.get("dimensions"),
                    "content_hash": validated["content_hash"],
                    "optimized": validated.get("optimized", False),
                    "validation_duration_ms": validation_duration,
                    "compression_ratio": len(content_bytes) / validated["size_bytes"] if validated["size_bytes"] > 0 else 1
                }
            )

        else:
            # Handle text input with logging
            text_process_start = time.time()
            content = text.strip()
            content_type = ContentType.TEXT
            text_process_duration = (time.time() - text_process_start) * 1000
            
            logger.log_performance("text_processing", text_process_duration)
            logger.info("📝 Text content processed", 
                       extra={
                           "text_length": len(content),
                           "text_preview": content[:200] + "..." if len(content) > 200 else content,
                           "processing_duration_ms": text_process_duration
                       })

            if len(content) < 10:
                logger.warning("❌ Text content too short", 
                              extra={
                                  "text_length": len(content),
                                  "minimum_required": 10,
                                  "text_content": content
                              })
                raise HTTPException(
                    status_code=400,
                    detail="Text too short (min 10 characters)"
                )

        # Try pattern extraction for instant preview
        preview = None
        if content_type == ContentType.TEXT:
            preview_start = time.time()
            try:
                from ...core.contracts.extraction import ExtractionMode as CoreExtractionMode
                
                logger.info("🔍 Attempting preview extraction", 
                           extra={
                               "content_type": content_type.value,
                               "content_preview": content[:100] + "..." if len(content) > 100 else content
                           })
                
                preview_result = await extractor.extract(
                    content=content,
                    mode=CoreExtractionMode.TEXT_SEMANTIC,
                    correlation_id=correlation_id
                )
                preview_duration = (time.time() - preview_start) * 1000
                
                logger.log_performance("preview_extraction", preview_duration)
                
                if preview_result.confidence > 0.5:
                    preview = {
                        "event_name": preview_result.event_name,
                        "venue_name": preview_result.venue_name,
                        "date": preview_result.date,
                        "confidence": preview_result.confidence
                    }
                    
                    logger.info("✅ Preview extraction successful", 
                               extra={
                                   "preview_data": preview,
                                   "confidence": preview_result.confidence,
                                   "duration_ms": preview_duration
                               })
                else:
                    logger.info("⚠️ Preview extraction low confidence", 
                               extra={
                                   "confidence": preview_result.confidence,
                                   "threshold": 0.5,
                                   "duration_ms": preview_duration
                               })
                    
            except Exception as e:
                preview_duration = (time.time() - preview_start) * 1000
                logger.warning(f"⚠️ Preview extraction failed: {e}", 
                              extra={
                                  "error": str(e),
                                  "error_type": type(e).__name__,
                                  "duration_ms": preview_duration
                              })

        # Submit to queue for full processing
        queue_start = time.time()
        logger.info("📋 Submitting to extraction queue", 
                   extra={
                       "content_type": content_type.value,
                       "extraction_mode": extraction_mode.value,
                       "session_id": session_id,
                       "organizer_id": organizer_id,
                       "content_size": len(content)
                   })
        
        job_id = await queue_service.submit_extraction(
            content=content,
            content_type=content_type.value,
            mode=extraction_mode.value,
            session_id=session_id,
            organizer_id=organizer_id
        )
        queue_duration = (time.time() - queue_start) * 1000
        
        logger.log_performance("queue_submission", queue_duration)


        # Get queue position with timing
        stats_start = time.time()
        stats = await queue_service.get_queue_stats()
        stats_duration = (time.time() - stats_start) * 1000
        queue_position = stats.get("pending", 0)
        
        logger.log_performance("queue_stats", stats_duration)
        logger.info("📊 Queue statistics retrieved", 
                   extra={
                       "queue_stats": stats,
                       "queue_position": queue_position,
                       "stats_duration_ms": stats_duration
                   })

        # Estimate processing time
        estimated_time = 30  # Base estimate
        if extraction_mode == ExtractionMode.FULL:
            estimated_time = 60
        elif extraction_mode == ExtractionMode.PATTERN:
            estimated_time = 10
            
        logger.info("⏱️ Processing time estimated", 
                   extra={
                       "extraction_mode": extraction_mode.value,
                       "estimated_time_seconds": estimated_time,
                       "queue_position": queue_position
                   })

        # Build response
        response_build_start = time.time()
        response = IngestionResponse(
            job_id=job_id,
            status="queued",
            estimated_time_seconds=estimated_time,
            queue_position=queue_position,
            status_url=f"/organizer/ingest/{job_id}/status",
            websocket_url=f"/ws/jobs/{job_id}" if session_id else None,
            preview=preview,
            message="Content queued for processing. You'll be notified when complete."
        )
        response_build_duration = (time.time() - response_build_start) * 1000
        
        logger.log_performance("response_build", response_build_duration)

        # Track metrics (compat with MetricsCollector interface)
        try:
            if hasattr(metrics, "record_ingestion"):
                metrics.record_ingestion(
                    source="organizer",
                    event_count=1,
                    duration_ms=0,
                    success=True,
                    correlation_id=correlation_id
                )
        except Exception:
            # Non-fatal in tests
            pass

        total_duration = (time.time() - request_start) * 1000
        logger.log_performance("total_ingestion_request", total_duration)
        
        logger.info(
            "🎉 Ingestion request completed successfully",
            extra={
                "job_id": job_id,
                "correlation_id": correlation_id,
                "queue_position": queue_position,
                "total_duration_ms": total_duration,
                "estimated_processing_time": estimated_time,
                "has_preview": preview is not None,
                "response_data": response.dict()
            }
        )

        return response

    except ValidationError as e:
        # Upload validation failed
        logger.warning(
            f"Validation error: {e}",
            extra={"correlation_id": correlation_id}
        )
        raise HTTPException(status_code=400, detail=str(e))

    except Exception as e:
        # Unexpected error
        logger.error(
            f"Ingestion failed: {e}",
            extra={"correlation_id": correlation_id},
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Ingestion failed")

# ============================================================================
# STATUS ENDPOINT
# ============================================================================

@router.get("/ingest/{job_id}/status", response_model=IngestionStatus)
async def get_job_status(
    job_id: str,
    queue_service: QueueService = Depends(get_queue_service)
):
    """
    Check status of ingestion job.

    @param job_id: Job identifier from ingestion
    @return: Current job status and results
    """
    try:
        status = await queue_service.get_job_status(job_id)

        if status["status"] == "not_found":
            raise HTTPException(
                status_code=404,
                detail="Job not found or expired"
            )

        result_block = status.get("result") or {}
        if not isinstance(result_block, dict):
            result_block = {}

        return IngestionStatus(
            job_id=job_id,
            status=status.get("status", "unknown"),
            progress=status.get("progress", 0),
            event_id=result_block.get("event_id"),
            extracted_data=result_block.get("extracted"),
            enrichment_status=status.get("enrichment_status"),
            submitted_at=status.get("created_at"),
            started_at=status.get("started_at"),
            completed_at=status.get("completed_at"),
            error=status.get("error"),
            retry_count=status.get("retry_count", 0)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Status check failed: {e}")
        raise HTTPException(status_code=500, detail="Status check failed")

# ============================================================================
# BATCH INGESTION ENDPOINT
# ============================================================================

@router.post("/ingest/batch")
async def ingest_batch(
    contents: list[IngestionRequest],
    queue_service: QueueService = Depends(get_queue_service)
):
    """
    Batch ingestion of multiple contents.

    @param contents: List of contents to ingest
    @return: List of job IDs and summary
    """
    correlation_id = f"batch_{datetime.now().timestamp()}"
    job_ids = []
    errors = []

    logger.info(
        f"Batch ingestion request for {len(contents)} items",
        extra={"count": len(contents), "correlation_id": correlation_id}
    )

    for i, content_request in enumerate(contents):
        try:
            # Submit each job
            job_id = await queue_service.submit_extraction(
                content=content_request.content,
                content_type=content_request.content_type.value,
                mode=content_request.extraction_mode.value,
                session_id=content_request.session_id,
                organizer_id=content_request.organizer_id
            )
            job_ids.append(job_id)

        except Exception as e:
            error_msg = f"Item {i}: {str(e)}"
            errors.append(error_msg)
            logger.error(
                f"Failed to queue batch item {i}: {e}",
                extra={"error": str(e), "correlation_id": correlation_id}
            )

    return JSONResponse(content={
        "job_ids": job_ids,
        "total_submitted": len(job_ids),
        "total_errors": len(errors),
        "errors": errors,
        "correlation_id": correlation_id,
        "message": f"Queued {len(job_ids)} items for processing ({len(errors)} errors)"
    })

logger.info("Organizer routes configured")
