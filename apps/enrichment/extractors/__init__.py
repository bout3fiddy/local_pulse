"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors for enrichment.
    Each extractor provides a clean interface to a specific external service.

Components:
    - BaseAPIExtractor: Abstract base class with shared functionality
    - GooglePlacesExtractor: Google Places API for venue information
    - SpotifyExtractor: Spotify API for music and artist data

Design Principles:
    - DRY: BaseAPIExtractor provides shared cost tracking, error handling
    - SRP: One extractor per API service
    - OCP: New extractors can be added by subclassing BaseAPIExtractor
    - Cost-optimized: Only essential enrichment sources

NOTE: Web search (Exa) has been removed for cost optimization.
      Enrichment now uses only Spotify + Google Places.
"""

import logging

from .base_extractor import (
    APIRequestError,
    BaseAPIExtractor,
    ConfigurationError,
    ExtractorError,
)
from .google_places_extractor import GooglePlacesExtractor
from .spotify_extractor import SpotifyExtractor

logger = logging.getLogger(__name__)


__all__ = [
    # Base class and exceptions
    "BaseAPIExtractor",
    "ExtractorError",
    "ConfigurationError",
    "APIRequestError",
    # Extractors
    "GooglePlacesExtractor",
    "SpotifyExtractor",
]
