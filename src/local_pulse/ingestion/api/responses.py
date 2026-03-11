"""
Response Models for Ingestion API

Purpose:
    Pydantic models for API response serialization.
"""

from pydantic import BaseModel

from local_pulse.ingestion import __version__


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
    is_event_poster: bool | None = None
    rejection_reason: str | None = None
    poster_id: str | None = None
    processing_time: float


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "healthy"
    version: str = __version__
    database_connected: bool


class ErrorResponse(BaseModel):
    """Error response model."""

    error: str
    detail: str | None = None


class UploadResponse(BaseModel):
    """
    Response model for combined detection+vision upload endpoint.

    @param success: Whether the request was successful (True for both new posters AND duplicates)
    @param accepted: Whether poster was accepted (True for both new AND duplicate)
    @param poster_id: Database ID of poster (new or existing if duplicate)
    @param poster_url: Public URL to the poster image
    @param event_url: URL to view the event page
    @param existing_event_url: URL to existing event (if duplicate detected)
    @param event_title: Event title extracted from vision (for display)
    @param venue_name: Venue name extracted from vision (may include city)
    @param is_duplicate: Whether duplicate detected
    @param duplicate_similarity: Match score if duplicate is detected
    @param processing_time: Total processing time in seconds
    @param vision_completed: Whether vision analysis succeeded
    @param message: Human-readable status message
    """

    success: bool = True
    accepted: bool = True
    run_id: str | None = None
    poster_id: str | None = None
    poster_url: str | None = None
    event_url: str | None = None
    existing_event_url: str | None = None
    event_title: str | None = None
    venue_name: str | None = None
    is_duplicate: bool = False
    duplicate_similarity: float | None = None
    processing_time: float = 0.0
    vision_completed: bool = False
    message: str = ""


class RunStatusResponse(BaseModel):
    """Response model for CLI run-status polling."""

    run_id: str
    poster_id: str
    status: str
    is_ready: bool
    is_processing: bool
    is_rejected: bool
    rejection_reason: str | None = None
    is_failed: bool
    failed_reason: str | None = None
    title: str | None = None
    published: bool
    event_url: str | None = None
    terminal: bool


class TokenVerificationResponse(BaseModel):
    """Response model for CLI token verification."""

    authenticated: bool = True
    email: str
