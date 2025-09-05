# Recipe: POST /ingest Endpoint Implementation

## Overview

Create the ingestion endpoint that accepts poster images or text content and initiates the asynchronous extraction and enrichment pipeline. This is the primary entry point for event organizers to add events to the system.

## Location

Create/Update files:

- `de_onderbuik_v4/api/routes/organizer.py` (new route file)
- `de_onderbuik_v4/api/stateless_api.py` (register route)
- `de_onderbuik_v4/api/models/ingestion.py` (request/response models)
- `de_onderbuik_v4/api/middleware/upload_validator.py` (file validation)

## Architecture Context

The ingestion endpoint:

- Accepts multipart/form-data with images or JSON with text
- Validates and preprocesses content
- Queues extraction job for async processing
- Returns immediately with job ID for tracking
- Supports session-based collaborative enhancement

## Implementation Instructions

### Step 1: Request/Response Models

Create `de_onderbuik_v4/api/models/ingestion.py`:

```python
"""
Ingestion Models - Request/Response Schemas

Purpose:
    Defines data models for the ingestion endpoint.
    Provides validation and serialization.

Critical Components:
    - IngestionRequest: Input validation
    - IngestionResponse: Response format
    - IngestionStatus: Status tracking model

Navigation Guide:
    1. Request models with validation (lines 30-100)
    2. Response models (lines 101-150)
    3. Status enum and tracking (lines 151-200)

Design Decisions:
    - Support both image and text input
    - Limit file size to 10MB for images
    - Return job ID immediately for async tracking
    - Trade-off: Simplicity over features - no batch upload initially

Dependencies:
    - Used by: organizer.py endpoint
    - Depends on: pydantic for validation
    - External: None

Example Usage:
    request = IngestionRequest(
        content_type="image",
        content=base64_image_data,
        metadata={"source": "whatsapp"}
    )

Performance Notes:
    - Validation: <5ms
    - Max upload size: 10MB
    - Timeout: 30s for upload
"""

from typing import Optional, Dict, Any, Literal
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, validator
import base64

# ============================================================================
# INGESTION MODELS
# ============================================================================

class ContentType(str, Enum):
    """Supported content types for ingestion."""
    TEXT = "text"
    IMAGE = "image"
    PDF = "pdf"  # Future support

class ExtractionMode(str, Enum):
    """Extraction strategies."""
    AUTO = "auto"      # System decides
    PATTERN = "pattern"  # Fast, free
    HYBRID = "hybrid"   # Pattern + LLM
    FULL = "full"      # Complete with narrative

class IngestionRequest(BaseModel):
    """
    Request model for content ingestion.

    Supports both direct text and image uploads.
    """

    # Content
    content_type: ContentType
    content: str  # Text directly or base64 for images

    # Options
    extraction_mode: ExtractionMode = ExtractionMode.AUTO
    priority: Literal["low", "normal", "high"] = "normal"

    # Context
    session_id: Optional[str] = None
    organizer_id: Optional[str] = None

    # Metadata
    source: Optional[str] = None  # "whatsapp", "web", "api"
    source_url: Optional[str] = None
    metadata: Dict[str, Any] = {}

    @validator('content')
    def validate_content_size(cls, v, values):
        """Validate content size limits."""
        if 'content_type' in values:
            if values['content_type'] == ContentType.IMAGE:
                # Check base64 size (roughly 1.33x original)
                max_base64_size = 10 * 1024 * 1024 * 1.33  # ~13.3MB
                if len(v) > max_base64_size:
                    raise ValueError(f"Image too large. Max 10MB.")
            elif values['content_type'] == ContentType.TEXT:
                # Limit text to 50KB
                if len(v) > 50 * 1024:
                    raise ValueError(f"Text too long. Max 50KB.")
        return v

    @validator('content')
    def validate_base64(cls, v, values):
        """Validate base64 encoding for images."""
        if 'content_type' in values and values['content_type'] == ContentType.IMAGE:
            try:
                # Try to decode to validate
                base64.b64decode(v)
            except Exception:
                raise ValueError("Invalid base64 image data")
        return v

class IngestionResponse(BaseModel):
    """
    Response model for successful ingestion.
    """

    # Job tracking
    job_id: str
    status: Literal["queued", "processing", "completed", "failed"]

    # Estimates
    estimated_time_seconds: int = 30
    queue_position: Optional[int] = None

    # Links
    status_url: str  # Endpoint to check status
    websocket_url: Optional[str] = None  # For real-time updates

    # Initial extraction (if pattern matching found something)
    preview: Optional[Dict[str, Any]] = None

    # Metadata
    submitted_at: datetime = Field(default_factory=datetime.now)
    message: str = "Content queued for processing"

class IngestionError(BaseModel):
    """
    Error response for failed ingestion.
    """
    error: str
    error_code: str
    details: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.now)

class IngestionStatus(BaseModel):
    """
    Status tracking for ingestion jobs.
    """
    job_id: str
    status: str
    progress: int = 0  # 0-100

    # Results
    event_id: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = None
    enrichment_status: Optional[str] = None

    # Timing
    submitted_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Errors
    error: Optional[str] = None
    retry_count: int = 0
```

### Step 2: Upload Validator Middleware

Create `de_onderbuik_v4/api/middleware/upload_validator.py`:

```python
"""
Upload Validator - File Upload Validation and Processing

Purpose:
    Validates uploaded files and converts to standard format.
    Handles multipart uploads and security checks.

Critical Components:
    - UploadValidator: Main validation class
    - FileTypeDetector: MIME type detection
    - SecurityScanner: Basic security checks

Navigation Guide:
    1. File type detection (lines 30-80)
    2. Size validation (lines 81-120)
    3. Security scanning (lines 121-180)
    4. Format conversion (lines 181-250)

Design Decisions:
    - Accept common image formats (JPEG, PNG, WebP)
    - Reject executables and scripts for security
    - Convert all images to base64 for queue transport
    - Trade-off: Processing overhead for security

Dependencies:
    - Used by: organizer.py endpoint
    - Depends on: Pillow for image processing
    - External: None

Example Usage:
    validator = UploadValidator()
    validated = await validator.validate(uploaded_file)
    base64_content = validated.to_base64()

Performance Notes:
    - Validation: 10-50ms per file
    - Conversion: 100-500ms for 5MB image
    - Memory: 3x file size during processing
"""

import io
import base64
import hashlib
from typing import Optional, BinaryIO
from PIL import Image
import magic

from core.observability.structured_logger import get_logger

class UploadValidator:
    """Validates and processes file uploads."""

    # Allowed MIME types
    ALLOWED_TYPES = {
        'image/jpeg': ['.jpg', '.jpeg'],
        'image/png': ['.png'],
        'image/webp': ['.webp'],
        'image/gif': ['.gif'],
        'text/plain': ['.txt'],
        'application/pdf': ['.pdf']  # Future
    }

    # Security constraints
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    MAX_IMAGE_DIMENSIONS = (10000, 10000)  # Prevent decompression bombs

    def __init__(self):
        self.logger = get_logger(__name__)
        self.mime_detector = magic.Magic(mime=True)

    async def validate_upload(self,
                             file_content: bytes,
                             claimed_type: str) -> Dict[str, Any]:
        """
        Validate uploaded file.

        @param file_content: Raw file bytes
        @param claimed_type: MIME type claimed by client
        @return: Validation result with processed content
        @raises: ValidationError on invalid file
        """
        try:
            # Check size
            if len(file_content) > self.MAX_FILE_SIZE:
                raise ValidationError(
                    f"File too large: {len(file_content)} bytes"
                )

            # Detect actual MIME type
            actual_type = self.mime_detector.from_buffer(file_content)

            if actual_type not in self.ALLOWED_TYPES:
                raise ValidationError(
                    f"File type not allowed: {actual_type}"
                )

            # Verify claimed type matches actual
            if claimed_type and claimed_type != actual_type:
                self.logger.warning(
                    "MIME type mismatch",
                    extra={
                        "claimed": claimed_type,
                        "actual": actual_type
                    }
                )

            # Process based on type
            if actual_type.startswith('image/'):
                return await self._process_image(file_content, actual_type)
            elif actual_type == 'text/plain':
                return await self._process_text(file_content)
            else:
                raise ValidationError(f"Unsupported type: {actual_type}")

        except Exception as e:
            self.logger.error(f"Upload validation failed: {e}")
            raise

    async def _process_image(self,
                           content: bytes,
                           mime_type: str) -> Dict[str, Any]:
        """
        Process and validate image upload.

        @param content: Image bytes
        @param mime_type: Detected MIME type
        @return: Processed image data
        """
        try:
            # Open with Pillow for validation
            img = Image.open(io.BytesIO(content))

            # Check dimensions
            if img.width > self.MAX_IMAGE_DIMENSIONS[0] or \
               img.height > self.MAX_IMAGE_DIMENSIONS[1]:
                raise ValidationError(
                    f"Image too large: {img.width}x{img.height}"
                )

            # Convert to RGB if needed (for consistency)
            if img.mode not in ('RGB', 'L'):
                img = img.convert('RGB')

            # Optimize for size (85% quality is usually good)
            output = io.BytesIO()
            img.save(output, format='JPEG', quality=85, optimize=True)
            optimized_content = output.getvalue()

            # Convert to base64
            base64_content = base64.b64encode(optimized_content).decode('utf-8')

            # Calculate hash for deduplication
            content_hash = hashlib.sha256(optimized_content).hexdigest()

            return {
                "content": base64_content,
                "content_type": "image",
                "original_format": mime_type,
                "dimensions": f"{img.width}x{img.height}",
                "size_bytes": len(optimized_content),
                "content_hash": content_hash,
                "optimized": len(optimized_content) < len(content)
            }

        except Exception as e:
            raise ValidationError(f"Image processing failed: {e}")

    async def _process_text(self, content: bytes) -> Dict[str, Any]:
        """
        Process text upload.

        @param content: Text bytes
        @return: Processed text data
        """
        try:
            # Decode text (assume UTF-8)
            text = content.decode('utf-8')

            # Basic cleaning
            text = text.strip()

            # Check for suspicious content
            if self._contains_suspicious_content(text):
                raise ValidationError("Text contains suspicious content")

            return {
                "content": text,
                "content_type": "text",
                "length": len(text),
                "content_hash": hashlib.sha256(content).hexdigest()
            }

        except UnicodeDecodeError:
            raise ValidationError("Invalid text encoding (expected UTF-8)")

    def _contains_suspicious_content(self, text: str) -> bool:
        """
        Check for potentially malicious content.

        @param text: Text to check
        @return: True if suspicious
        """
        suspicious_patterns = [
            '<script',  # XSS attempts
            'javascript:',  # XSS
            'DROP TABLE',  # SQL injection
            '../',  # Path traversal
        ]

        text_lower = text.lower()
        return any(pattern.lower() in text_lower for pattern in suspicious_patterns)

class ValidationError(Exception):
    """Upload validation error."""
    pass
```

### Step 3: Main Ingestion Endpoint

Create `de_onderbuik_v4/api/routes/organizer.py`:

```python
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
    - External: OpenRouter vision model (google/gemini-2.0-flash-exp) for poster analysis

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
import base64

from api.models.ingestion import (
    IngestionRequest,
    IngestionResponse,
    IngestionError,
    IngestionStatus,
    ContentType,
    ExtractionMode
)
from api.middleware.upload_validator import UploadValidator, ValidationError
from core.queue.queue_service import QueueService
from core.extraction.unified import UnifiedExtractor
from core.observability.structured_logger import get_logger
from core.observability.metrics_implementation import MetricsCollector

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
    from main import queue_service
    return queue_service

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

        # Track metrics
        metrics.increment(
            "ingestion_requests",
            labels={
                "content_type": content_type.value,
                "mode": extraction_mode.value,
                "source": "organizer"
            }
        )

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

        return IngestionStatus(
            job_id=job_id,
            status=status["status"],
            progress=status.get("progress", 0),
            event_id=status.get("result", {}).get("event_id"),
            extracted_data=status.get("result", {}).get("extracted"),
            enrichment_status=status.get("enrichment_status"),
            submitted_at=status["created_at"],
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
```

### Step 4: Register Routes in Main API

Update `de_onderbuik_v4/api/stateless_api.py`:

```python
# Add to imports
from api.routes import organizer

# In create_app() function, add:
app.include_router(organizer.router)

# Also initialize queue service at startup:
@app.on_event("startup")
async def startup():
    # Initialize ChromaDB
    global chromadb_client
    chromadb_client = get_chromadb_client()

    # Initialize queue service
    global queue_service
    queue_service = QueueService(chromadb_client)

    # Start worker pool
    global worker_pool
    worker_pool = WorkerPool(chromadb_client)
    await worker_pool.start()

@app.on_event("shutdown")
async def shutdown():
    # Stop worker pool
    await worker_pool.stop()
```

## Testing Requirements

Create `tests/integration/test_ingestion.py`:

```python
"""
Ingestion Endpoint Test Coverage:
1. File upload validation
2. Text ingestion
3. Invalid input rejection
4. Queue submission
5. Status checking
6. Preview generation
7. Session notification
"""

async def test_image_upload():
    """Test poster image upload."""

async def test_text_ingestion():
    """Test direct text input."""

async def test_validation_errors():
    """Test input validation."""

async def test_job_tracking():
    """Test job status endpoint."""

async def test_preview_generation():
    """Test instant preview for text."""
```

## Validation Checklist

- [ ] Accepts both image and text input
- [ ] Validates file types and sizes
- [ ] Prevents malicious uploads
- [ ] Queues job successfully
- [ ] Returns job ID for tracking
- [ ] Provides instant preview when possible
- [ ] Status endpoint works
- [ ] Session notifications sent
- [ ] Comprehensive error handling
- [ ] Metrics and logging

## Expected Outcomes

1. **Simple ingestion** - one endpoint for all content
2. **Immediate response** - no blocking on processing
3. **Job tracking** - monitor progress
4. **Preview feature** - instant feedback
5. **Secure uploads** - validated and sanitized

## Common Pitfalls to Avoid

1. **Don't process synchronously** - always queue
2. **Don't trust client MIME types** - always detect
3. **Don't skip size limits** - prevent abuse
4. **Don't forget deduplication** - check content hash
5. **Don't lose correlation** - track through pipeline

## CORS Configuration

Add CORS for web interface:

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Frontend URL
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)
```

## Next Steps

After implementing ingestion endpoint:

1. Connect enrichment pipeline (Recipe 005)
2. Test with real poster images
3. Add WebSocket support for real-time updates
4. Implement batch upload
5. Add progress tracking

---

_"Ingest once, enrich continuously."_
