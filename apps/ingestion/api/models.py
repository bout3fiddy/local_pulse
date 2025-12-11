"""
Request and Response Models for Ingestion API

Purpose:
    Pydantic models for API request validation and response serialization.
"""

from typing import List, Optional
from pydantic import BaseModel, HttpUrl, field_validator


class IngestionResponse(BaseModel):
    """
    Response model for poster ingestion.

    @param accepted: Whether poster was accepted
    @param is_event_poster: Always True if poster detected (assumes all are events)
    @param rejection_reason: Reason for rejection (if rejected)
    @param poster_id: Database ID (if accepted)
    @param processing_time: Total processing time in seconds
    """
    accepted: bool
    is_event_poster: Optional[bool] = None
    rejection_reason: Optional[str] = None
    poster_id: Optional[str] = None
    processing_time: float


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    version: str = "1.0.0"
    database_connected: bool


class StatsResponse(BaseModel):
    """Ingestion statistics response."""
    total_ingested: int
    accepted: int
    rejected: int
    rejected_no_poster: int
    rejected_duplicate: int
    acceptance_rate: float
    avg_processing_time: float


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None


class UploadRequest(BaseModel):
    """
    Request model for upload endpoint form fields.
    
    All fields are optional - user can provide additional context when uploading.
    
    @param user_provided_urls: List of user-provided website URLs (max 2000 chars each, HTTP/HTTPS only)
    @param location_hint: Location hint for venue resolution (max 255 chars)
    @param extra_context: Additional context about the event (max 5000 chars)
    @param ticketing_url: Ticketing/purchase URL (max 2000 chars, HTTP/HTTPS only)
    """
    user_provided_urls: Optional[List[str]] = None
    location_hint: Optional[str] = None
    extra_context: Optional[str] = None
    ticketing_url: Optional[str] = None
    
    @field_validator('user_provided_urls')
    @classmethod
    def validate_urls(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        """Validate URL list fields are HTTP/HTTPS and within length limits."""
        if v is None:
            return v
        validated = []
        for url in v:
            if not url or not isinstance(url, str):
                continue
            url = url.strip()
            if not url:
                continue
            if len(url) > 2000:
                raise ValueError('URL must be 2000 characters or less')
            if not (url.startswith('http://') or url.startswith('https://')):
                raise ValueError('URL must start with http:// or https://')
            # Block localhost and file:// for security
            if 'localhost' in url.lower() or '127.0.0.1' in url or url.startswith('file://'):
                raise ValueError('Localhost and file:// URLs are not allowed')
            validated.append(url)
        return validated if validated else None
    
    @field_validator('ticketing_url')
    @classmethod
    def validate_url(cls, v: Optional[str]) -> Optional[str]:
        """Validate URL fields are HTTP/HTTPS and within length limits."""
        if v is None:
            return v
        if len(v) > 2000:
            raise ValueError('URL must be 2000 characters or less')
        if not (v.startswith('http://') or v.startswith('https://')):
            raise ValueError('URL must start with http:// or https://')
        # Block localhost and file:// for security
        if 'localhost' in v.lower() or '127.0.0.1' in v or v.startswith('file://'):
            raise ValueError('Localhost and file:// URLs are not allowed')
        return v
    
    @field_validator('location_hint')
    @classmethod
    def validate_location_hint(cls, v: Optional[str]) -> Optional[str]:
        """Validate location_hint is within length limit."""
        if v is None:
            return v
        if len(v) > 255:
            raise ValueError('Location hint must be 255 characters or less')
        return v
    
    @field_validator('extra_context')
    @classmethod
    def validate_extra_context(cls, v: Optional[str]) -> Optional[str]:
        """Validate extra_context is within length limit."""
        if v is None:
            return v
        if len(v) > 5000:
            raise ValueError('Extra context must be 5000 characters or less')
        return v


class UploadResponse(BaseModel):
    """
    Response model for combined detection+vision upload endpoint.
    
    @param success: Alias for accepted (for frontend compatibility)
    @param accepted: Whether poster was accepted
    @param poster_id: Database ID (if accepted)
    @param event_url: URL to view the event (if accepted)
    @param existing_event_url: URL to existing event (if duplicate detected)
    @param event_title: Event title extracted from vision (for display)
    @param venue_name: Venue name extracted from vision (may include city)
    @param rejection_reason: Reason for rejection (if rejected)
    @param is_duplicate: Whether duplicate detected
    @param duplicate_poster_id: ID of existing duplicate
    @param sscd_similarity: Similarity score if duplicate
    @param processing_time: Total processing time in seconds
    @param vision_completed: Whether vision analysis succeeded
    """
    success: bool = False  # Alias for accepted, set in endpoint
    accepted: bool
    poster_id: Optional[str] = None
    event_url: Optional[str] = None
    existing_event_url: Optional[str] = None  # NEW: URL to existing duplicate event
    event_title: Optional[str] = None
    venue_name: Optional[str] = None
    rejection_reason: Optional[str] = None
    is_duplicate: bool = False
    duplicate_poster_id: Optional[str] = None
    sscd_similarity: Optional[float] = None
    processing_time: float
    vision_completed: bool = False


