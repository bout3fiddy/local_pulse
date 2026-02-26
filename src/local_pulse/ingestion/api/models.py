"""
Request and Response Models for Ingestion API

Purpose:
    Pydantic models for API request validation and response serialization.

Note:
    Models are organized into separate files for SRP compliance.
    This module re-exports all models for backwards compatibility.
"""

# Re-export request models
from local_pulse.ingestion.api.requests import UploadRequest

# Re-export response models
from local_pulse.ingestion.api.responses import (
    ErrorResponse,
    HealthResponse,
    IngestionResponse,
    UploadResponse,
)

__all__ = [
    "IngestionResponse",
    "HealthResponse",
    "ErrorResponse",
    "UploadRequest",
    "UploadResponse",
]
