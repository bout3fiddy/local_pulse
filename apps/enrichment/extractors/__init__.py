"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors for enrichment.
    Each extractor provides a clean interface to a specific external service.

Components:
    - BaseAPIExtractor: Abstract base class with shared functionality
    - GooglePlacesExtractor: Google Places API for venue information
    - PhotonExtractor: Photon (OpenStreetMap) for venue lookup
    - SpotifyExtractor: Spotify API for music and artist data (facade)
    - SpotifyResultParser: Transforms Spotify API responses (SRP compliance)
    - SpotifyTokenManager: Manages Spotify credentials (SRP compliance)

Design Principles:
    - DRY: BaseAPIExtractor provides shared cost tracking, error handling
    - SRP: One extractor per API service, with parsing/auth separated
    - OCP: New extractors can be added by subclassing BaseAPIExtractor
    - Cost-optimized: Only essential enrichment sources

NOTE: Web search (Exa) has been removed for cost optimization.
      Enrichment now uses Spotify + venue lookup providers (Google Places, Photon).
"""

import logging

from .base_extractor import (
    APIRequestError,
    BaseAPIExtractor,
    ConfigurationError,
    ExtractorError,
)
from .google_places_extractor import GooglePlacesExtractor
from .photon_extractor import PhotonExtractor
from .spotify_extractor import SpotifyExtractor
from .spotify_result_parser import SpotifyResultParser
from .spotify_token_manager import SpotifyConfigurationError, SpotifyTokenManager

logger = logging.getLogger(__name__)


__all__ = [
    # Base class and exceptions
    "BaseAPIExtractor",
    "ExtractorError",
    "ConfigurationError",
    "APIRequestError",
    # Extractors
    "GooglePlacesExtractor",
    "PhotonExtractor",
    "SpotifyExtractor",
    # Spotify components (SRP compliance)
    "SpotifyResultParser",
    "SpotifyTokenManager",
    "SpotifyConfigurationError",
]
