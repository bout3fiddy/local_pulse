"""
Ingestion Service - Poster Detection, Vision Analysis, and Deduplication

Consolidated service combining detection, vision analysis, and deduplication.
Provides two endpoints:
    - /ingest: Legacy detection + deduplication only
    - /upload: Full pipeline (detection + vision + deduplication)

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, models, dependencies, migrations)
    - core/: Business logic (pipeline, combined_processor, database, storage)
    - extractors/: Moondream detection, SSCD deduplication, QR decoding
"""

__version__ = "2.0.0"

