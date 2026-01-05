"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors for enrichment.
    Each extractor provides a clean interface to a specific external service.

Components:
    - BaseAPIExtractor: Abstract base class with shared functionality
    - GooglePlacesExtractor: Google Places API for venue information
    - SpotifyExtractor: Spotify API for music and artist data (facade)
    - SpotifyResultParser: Transforms Spotify API responses (SRP compliance)
    - SpotifyTokenManager: Manages Spotify credentials (SRP compliance)

Design Principles:
    - DRY: BaseAPIExtractor provides shared cost tracking, error handling
    - SRP: One extractor per API service, with parsing/auth separated
    - OCP: New extractors can be added by subclassing BaseAPIExtractor
    - Cost-optimized: Only essential enrichment sources

NOTE: Web search (Exa) has been removed for cost optimization.
      Places Autocomplete is used for user-driven venue selection; Stage 2 skips Places lookups.
"""

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from apps.experimental.google_places_extractor import GooglePlacesExtractor

from .base_extractor import (
    APIRequestError,
    BaseAPIExtractor,
    ConfigurationError,
    ExtractorError,
)
from .google_places_autocomplete_extractor import GooglePlacesAutocompleteExtractor
from .spotify_extractor import SpotifyExtractor
from .spotify_result_parser import SpotifyResultParser
from .spotify_token_manager import SpotifyConfigurationError, SpotifyTokenManager


def __getattr__(name: str) -> Any:
    if name == "GooglePlacesExtractor":
        from apps.experimental.google_places_extractor import GooglePlacesExtractor

        return GooglePlacesExtractor
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


logger = logging.getLogger(__name__)


__all__ = [
    # Base class and exceptions
    "BaseAPIExtractor",
    "ExtractorError",
    "ConfigurationError",
    "APIRequestError",
    # Extractors
    "GooglePlacesAutocompleteExtractor",
    "GooglePlacesExtractor",
    "SpotifyExtractor",
    # Spotify components (SRP compliance)
    "SpotifyResultParser",
    "SpotifyTokenManager",
    "SpotifyConfigurationError",
]
