"""
API Middleware Package - Request Processing Middleware

Purpose:
    Centralized location for all API middleware components.
    Handles cross-cutting concerns like validation, security, and monitoring.

Critical Components:
    - upload_validator: File upload validation and processing
    - (future): auth, rate_limiting, cors middleware

Navigation Guide:
    1. Import middleware from specific modules
    2. All middleware follows FastAPI dependency patterns
    3. Use dependency injection for configuration

Design Decisions:
    - Separate middleware per concern
    - Async/await for non-blocking operations
    - Comprehensive error handling with structured logging
    - Trade-off: Modularity over single-file simplicity

Dependencies:
    - Used by: API routes and endpoints
    - Depends on: FastAPI, Pydantic, structured logging
    - External: Pillow for image processing, python-magic for MIME detection

Example Usage:
    from api.middleware.upload_validator import UploadValidator
    
    validator = UploadValidator()
    validated = await validator.validate_upload(file_bytes, mime_type)

Performance Notes:
    - Validation overhead: 10-50ms per file
    - Memory usage: 3x file size during processing
    - Supports concurrent validation
"""

from .upload_validator import UploadValidator, ValidationError

__all__ = [
    "UploadValidator",
    "ValidationError"
]
