"""
Enrichment Service - Event Data Enrichment and Analysis

Purpose:
    Complete enrichment service combining business logic and API service.
    Merges de_onderbuik library with enrichment_worker API wrapper.

Structure:
    - api.py: HTTP endpoints for Pub/Sub push handler
    - main.py: Worker entry point (logging/env setup)
    - worker.py: EnrichmentWorker lifecycle manager (side-effect free)

Pipeline implementation now lives in:
    - apps/pipeline/enrichment/
    - apps/pipeline/metrics/
    - apps/integrations/
"""

__version__ = "2.0.0"
