"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors for enrichment.
    Each extractor provides a clean interface to a specific external service.

Components:
    - BaseAPIExtractor: Abstract base class with shared functionality
    - SoundCloudExtractor: SoundCloud API for music and artist data

Design Principles:
    - DRY: BaseAPIExtractor provides shared cost tracking, error handling
    - SRP: One extractor per API service, with parsing/auth separated
    - OCP: New extractors can be added by subclassing BaseAPIExtractor
    - Cost-optimized: Only essential enrichment sources

NOTE: Web search (Exa) has been removed for cost optimization.
      Places Autocomplete is used for user-driven venue selection; Stage 2 skips Places lookups.
"""

from local_pulse.integrations.extractors.base import (
    APIRequestError,
    BaseAPIExtractor,
    ConfigurationError,
    ExtractorError,
)
from local_pulse.integrations.google_places.autocomplete import GooglePlacesAutocompleteExtractor

from .soundcloud_extractor import SoundCloudExtractor

__all__ = [
    # Base class and exceptions
    "BaseAPIExtractor",
    "ExtractorError",
    "ConfigurationError",
    "APIRequestError",
    # Extractors
    "GooglePlacesAutocompleteExtractor",
    "SoundCloudExtractor",
]
