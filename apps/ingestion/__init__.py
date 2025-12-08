"""
Ingestion Service - Stage 1 Fast Lane Pipeline

Stage 1 of the 3-stage architecture: SSCD deduplication, QR decode, and storage.
Provides two endpoints:
    - /ingest: Legacy pipeline (still uses Moondream)
    - /upload: Stage 1 pipeline (SSCD dedupe + QR decode, no Moondream/vision)

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, models, dependencies, migrations)
    - core/: Business logic (pipeline, combined_processor, database, storage)
    - extractors/: SSCD deduplication, QR decoding
"""

__version__ = "2.0.0"

