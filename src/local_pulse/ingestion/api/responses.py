"""
Response Models for Ingestion API

Purpose:
    Pydantic models for API response serialization.
"""

from pydantic import BaseModel

from local_pulse.ingestion import __version__


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "healthy"
    version: str = __version__
    database_connected: bool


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
