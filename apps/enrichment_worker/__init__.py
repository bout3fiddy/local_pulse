"""
Enrichment Worker Service

Background worker that polls the database for pending posters,
runs the enrichment pipeline, and stores results.

Structure:
    - main.py: Worker polling loop and orchestration
    - config.py: Configuration and environment variables
"""

__version__ = "1.0.0"

