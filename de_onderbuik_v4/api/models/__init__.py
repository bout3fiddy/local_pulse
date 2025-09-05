"""
API Models Package - Request/Response Schemas

Purpose:
    Centralized location for all API request and response models.
    Provides validation and serialization for all endpoints.

Critical Components:
    - ingestion: Ingestion endpoint models
    - (future): auth, search, response models

Navigation Guide:
    1. Import models from specific modules
    2. All models use Pydantic for validation
    3. Follow naming convention: [Feature][Request|Response|Error]

Design Decisions:
    - Pydantic for validation and serialization
    - Separate models per feature area
    - Common base models for shared fields
    - Trade-off: Organization over single-file simplicity

Dependencies:
    - Used by: All API endpoints
    - Depends on: Pydantic, datetime
    - External: None

Example Usage:
    from api.models.ingestion import IngestionRequest, IngestionResponse
    
    request = IngestionRequest(
        content_type="image",
        content=base64_data
    )

Performance Notes:
    - Validation: <5ms per request
    - Serialization: <1ms per response
    - Memory: ~1KB per model instance
"""

# Re-export commonly used models for convenience
from .ingestion import (
    IngestionRequest,
    IngestionResponse,
    IngestionError,
    IngestionStatus,
    ContentType,
    ExtractionMode
)

__all__ = [
    "IngestionRequest",
    "IngestionResponse", 
    "IngestionError",
    "IngestionStatus",
    "ContentType",
    "ExtractionMode"
]
