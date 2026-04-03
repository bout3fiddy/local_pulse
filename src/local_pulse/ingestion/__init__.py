"""
Ingestion Service - Upload and Structured Deduplication

Handles poster upload, structured metadata deduplication, and storage.
Part of the two-container topology (frontend + queue-worker); enrichment
is triggered asynchronously via Absurd task spawn after upload.

Provides endpoint:
    - /upload: Structured dedupe pipeline (no vision)

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, models, dependencies, migrations)
    - core/: Business logic (pipeline, combined_processor, database, storage)
"""

__version__ = "2.0.0"
