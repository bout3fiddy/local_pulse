"""
Container 1: Poster Ingestion Service

Consolidated service for poster detection and deduplication.
Zero dependencies on enrichment pipeline (de_onderbuik).
Assumes all detected posters are event posters.

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, models, dependencies, migrations)
    - core/: Business logic (pipeline, database)
    - extractors/: Detection, SSCD deduplication
"""

__version__ = "1.0.0"

