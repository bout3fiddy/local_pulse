"""
Ingestion Service - Stage 1 Fast Lane Pipeline

Stage 1 of the 3-stage architecture: SSCD deduplication and storage.
Provides endpoint:
    - /upload: Stage 1 pipeline (SSCD dedupe, no vision)

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, models, dependencies, migrations)
    - core/: Business logic (pipeline, combined_processor, database, storage)
    - extractors/: shared helpers for Stage 1
"""

__version__ = "2.0.0"
