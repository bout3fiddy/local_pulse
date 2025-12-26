"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors for enrichment.
    Each extractor provides a clean interface to a specific external service.

Components:
    - GooglePlacesExtractor: Google Places API for venue information
    - SpotifyExtractor: Spotify API for music and artist data

Design Principles:
    - Single responsibility: One extractor per API service
    - Consistent interfaces
    - Cost-optimized: Only essential enrichment sources

NOTE: Web search (Exa) has been removed for cost optimization.
      Enrichment now uses only Spotify + Google Places.
"""

import logging

from .google_places_extractor import GooglePlacesExtractor
from .spotify_extractor import SpotifyExtractor

logger = logging.getLogger(__name__)


__all__ = [
    # Extractors
    "GooglePlacesExtractor",
    "SpotifyExtractor",
]
