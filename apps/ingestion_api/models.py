"""
Request and Response Models for Ingestion API

Purpose:
    Pydantic models for API request validation and response serialization.
"""

from typing import Optional
from pydantic import BaseModel


class IngestionResponse(BaseModel):
    """
    Response model for poster ingestion.

    @param accepted: Whether poster was accepted
    @param is_event_poster: Classification result (if detected)
    @param rejection_reason: Reason for rejection (if rejected)
    @param poster_id: Database ID (if accepted)
    @param processing_time: Total processing time in seconds
    @param classification_confidence: Moondream confidence score
    """
    accepted: bool
    is_event_poster: Optional[bool] = None
    rejection_reason: Optional[str] = None
    poster_id: Optional[str] = None
    processing_time: float
    classification_confidence: Optional[float] = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    version: str = "1.0.0"
    database_connected: bool
    moondream_api_configured: bool


class StatsResponse(BaseModel):
    """Ingestion statistics response."""
    total_ingested: int
    accepted: int
    rejected: int
    rejected_non_event: int
    rejected_duplicate: int
    acceptance_rate: float
    avg_processing_time: float


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None


