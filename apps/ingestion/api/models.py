"""
Request and Response Models for Ingestion API

Purpose:
    Pydantic models for API request validation and response serialization.
"""

from pydantic import BaseModel, field_validator

from apps.shared.constants import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)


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
    version: str = "1.0.0"
    database_connected: bool


class ErrorResponse(BaseModel):
    """Error response model."""

    error: str
    detail: str | None = None


class UploadRequest(BaseModel):
    """
    Request model for upload endpoint form fields.

    All fields are optional - user can provide additional context when uploading.

    @param user_provided_urls: List of user-provided website URLs (max 2000 chars each, HTTP/HTTPS only)
    @param location_hint: Location hint for venue resolution (max 255 chars)
    @param extra_context: Additional context about the event (max 5000 chars)
    @param ticketing_url: Ticketing/purchase URL (max 2000 chars, HTTP/HTTPS only)
    """

    user_provided_urls: list[str] | None = None
    location_hint: str | None = None
    extra_context: str | None = None
    ticketing_url: str | None = None

    @staticmethod
    def _validate_single_url(url: str) -> str:
        """Validate a single URL is HTTP/HTTPS and within length limits.

        @param url: URL string to validate (must be pre-stripped)
        @return: Validated URL string
        @raises ValueError: If URL fails validation
        """
        if len(url) > MAX_URL_LENGTH:
            raise ValueError("URL must be 2000 characters or less")
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        # Block localhost and file:// for security
        if "localhost" in url.lower() or "127.0.0.1" in url or url.startswith("file://"):
            raise ValueError("Localhost and file:// URLs are not allowed")
        return url

    @field_validator("user_provided_urls")
    @classmethod
    def validate_urls(cls, v: list[str] | None) -> list[str] | None:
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
            validated.append(cls._validate_single_url(url))
        return validated if validated else None

    @field_validator("ticketing_url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        """Validate URL fields are HTTP/HTTPS and within length limits."""
        if v is None:
            return v
        return cls._validate_single_url(v)

    @field_validator("location_hint")
    @classmethod
    def validate_location_hint(cls, v: str | None) -> str | None:
        """Validate location_hint is within length limit."""
        if v is None:
            return v
        if len(v) > MAX_LOCATION_HINT_LENGTH:
            raise ValueError("Location hint must be 255 characters or less")
        return v

    @field_validator("extra_context")
    @classmethod
    def validate_extra_context(cls, v: str | None) -> str | None:
        """Validate extra_context is within length limit."""
        if v is None:
            return v
        if len(v) > MAX_EXTRA_CONTEXT_LENGTH:
            raise ValueError("Extra context must be 5000 characters or less")
        return v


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
    @param duplicate_similarity: Similarity score if duplicate (renamed from sscd_similarity)
    @param processing_time: Total processing time in seconds
    @param vision_completed: Whether vision analysis succeeded
    @param message: Human-readable status message
    """

    success: bool = True
    accepted: bool = True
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
