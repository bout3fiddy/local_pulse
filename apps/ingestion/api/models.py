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
    moondream_api_configured: bool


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


class UploadResponse(BaseModel):
    """
    Response model for combined detection+vision upload endpoint.
    
    @param accepted: Whether poster was accepted
    @param poster_id: Database ID (if accepted)
    @param rejection_reason: Reason for rejection (if rejected)
    @param is_duplicate: Whether duplicate detected
    @param duplicate_poster_id: ID of existing duplicate
    @param sscd_similarity: Similarity score if duplicate
    @param processing_time: Total processing time in seconds
    @param vision_completed: Whether vision analysis succeeded
    """
    accepted: bool
    poster_id: Optional[str] = None
    rejection_reason: Optional[str] = None
    is_duplicate: bool = False
    duplicate_poster_id: Optional[str] = None
    sscd_similarity: Optional[float] = None
    processing_time: float
    vision_completed: bool = False


