"""
Container 1: Poster Ingestion Service

Consolidated service for poster detection, classification, and deduplication.
Zero dependencies on enrichment pipeline (de_onderbuik).

Structure:
    - main.py: FastAPI application entry point
    - api/: Web layer (routes, models, dependencies, migrations)
    - core/: Business logic (pipeline, database)
    - extractors/: Detection, classification, SSCD deduplication
"""

__version__ = "1.0.0"

