"""
Enrichment Service - Event Data Enrichment and Analysis

Purpose:
    Complete enrichment service combining business logic and API service.
    Merges de_onderbuik library with enrichment_worker API wrapper.

Structure:
    - main.py: FastAPI service entry point
    - api.py: HTTP endpoints
    - config.py: Configuration management
    - secrets.py: Secret management (Cloud/local)
    - core/: OpenRouter LLM client
    - enrichment/: Smart search, consolidation, description enhancement
    - extractors/: Spotify, Google Places, Photon, Google CSE
    - scrapers/: Website scraping and synthesis
    - utils/: Cost tracking, Rich UI utilities
"""

__version__ = "2.0.0"
