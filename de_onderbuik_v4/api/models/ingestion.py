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
from pydantic import BaseModel, Field, field_validator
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

    @field_validator('content')
    @classmethod
    def validate_content_size(cls, v, info):
        """Validate content size limits."""
        if info.data and 'content_type' in info.data:
            if info.data['content_type'] == ContentType.IMAGE:
                # Check base64 size (roughly 1.33x original)
                max_base64_size = 10 * 1024 * 1024 * 1.33  # ~13.3MB
                if len(v) > max_base64_size:
                    raise ValueError(f"Image too large. Max 10MB.")
            elif info.data['content_type'] == ContentType.TEXT:
                # Limit text to 50KB
                if len(v) > 50 * 1024:
                    raise ValueError(f"Text too long. Max 50KB.")
        return v

    @field_validator('content')
    @classmethod
    def validate_base64(cls, v, info):
        """Validate base64 encoding for images."""
        if info.data and 'content_type' in info.data and info.data['content_type'] == ContentType.IMAGE:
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
