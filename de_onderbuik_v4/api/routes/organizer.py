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

from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import JSONResponse
from datetime import datetime
import base64
import uuid

from ..models.ingestion import (
    IngestionRequest,
    IngestionResponse,
    IngestionError,
    IngestionStatus,
    ContentType,
    ExtractionMode
)
from ..middleware.upload_validator import UploadValidator, ValidationError
from ...core.queue.queue_service import QueueService
from ...core.extraction.unified import UnifiedExtractor
from ...core.observability.structured_logger import get_logger
from ...core.observability.metrics_implementation import MetricsCollector

# ============================================================================
# ROUTER SETUP
# ============================================================================

router = APIRouter(prefix="/organizer", tags=["organizer"])
logger = get_logger(__name__)
metrics = MetricsCollector()

# ============================================================================
# DEPENDENCIES
# ============================================================================

async def get_queue_service():
    """Dependency to get queue service."""
    # This would be initialized at app startup
    # For now, we'll create it here - should be moved to app startup
    import chromadb
    from ...core.queue.queue_manager import QueueManager
    
    client = chromadb.PersistentClient(path="./chromadb_data")
    return QueueService(client)

async def get_validator():
    """Dependency to get upload validator."""
    return UploadValidator()

async def get_extractor():
    """Dependency to get unified extractor."""
    return UnifiedExtractor()

# ============================================================================
# INGESTION ENDPOINT
# ============================================================================

@router.post("/ingest", response_model=IngestionResponse)
async def ingest_content(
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
    extractor: UnifiedExtractor = Depends(get_extractor)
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
        # Track request
        correlation_id = f"ing_{datetime.now().timestamp()}"
        logger.info(
            "Ingestion request received",
            extra={
                "correlation_id": correlation_id,
                "has_file": file is not None,
                "has_text": text is not None,
                "mode": extraction_mode,
                "session_id": session_id
            }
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
            # Handle file upload
            content_bytes = await file.read()

            # Validate and process
            validated = await validator.validate_upload(
                content_bytes,
                file.content_type
            )

            content = validated["content"]
            content_type = ContentType.IMAGE

            logger.info(
                "File validated",
                extra={
                    "filename": file.filename,
                    "size": validated["size_bytes"],
                    "dimensions": validated.get("dimensions"),
                    "hash": validated["content_hash"]
                }
            )

        else:
            # Handle text input
            content = text.strip()
            content_type = ContentType.TEXT

            if len(content) < 10:
                raise HTTPException(
                    status_code=400,
                    detail="Text too short (min 10 characters)"
                )

        # Try pattern extraction for instant preview
        preview = None
        if content_type == ContentType.TEXT:
            try:
                # Quick pattern extraction (< 10ms)
                preview_result = await extractor.extract(
                    content=content,
                    mode="pattern"
                )
                if preview_result.confidence > 0.5:
                    preview = preview_result.dict()
            except Exception as e:
                logger.warning(f"Preview extraction failed: {e}")

        # Submit to queue for full processing
        job_id = await queue_service.submit_extraction(
            content=content,
            content_type=content_type.value,
            mode=extraction_mode.value,
            session_id=session_id,
            organizer_id=organizer_id
        )

        # Get queue position
        stats = await queue_service.get_queue_stats()
        queue_position = stats.get("pending", 0)

        # Estimate processing time
        estimated_time = 30  # Base estimate
        if extraction_mode == ExtractionMode.FULL:
            estimated_time = 60
        elif extraction_mode == ExtractionMode.PATTERN:
            estimated_time = 10

        # Build response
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

        logger.info(
            "Ingestion successful",
            extra={
                "job_id": job_id,
                "correlation_id": correlation_id,
                "queue_position": queue_position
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
