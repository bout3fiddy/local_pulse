"""
Ingestion Service - Drafts/Publish Pipeline

Provides the drafts/publish API, CLI token verification, and legacy run-status
polling. The upload endpoint is permanently retired (410 Gone); new event
creation goes through the drafts API backed by PublishService.

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, auth, state, response models)
    - core/: Business logic (publish_service, database, storage, dedupe)
"""

__version__ = "2.0.0"
