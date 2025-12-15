"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors for enrichment.
    Each extractor provides a clean interface to a specific external service.

Components:
    - WebSearchExtractor: Abstract base class for search providers
    - ExaExtractor: Primary search provider (Exa.ai semantic search)
    - GooglePlacesExtractor: Google Places API for venue information
    - SpotifyExtractor: Spotify API for music and artist data
    - get_web_search_extractor(): Factory for search provider selection

Design Principles:
    - Single responsibility: One extractor per API service
    - Consistent interfaces via abstract base classes
    - Environment-based provider selection
"""

import logging
import os
from typing import Optional

from .base import WebSearchExtractor, SearchResult, SearchResponse, EntityEnrichmentResult
from .google_places_extractor import GooglePlacesExtractor
from .spotify_extractor import SpotifyExtractor

logger = logging.getLogger(__name__)

# Lazy import for Exa to handle missing dependency gracefully
_exa_extractor_class = None


def _get_exa_class():
    """Lazy load ExaExtractor to handle missing exa-py gracefully."""
    global _exa_extractor_class
    if _exa_extractor_class is None:
        try:
            from .exa_extractor import ExaExtractor
            _exa_extractor_class = ExaExtractor
        except ImportError:
            logger.warning("ExaExtractor not available - exa-py not installed")
            _exa_extractor_class = False  # Mark as unavailable
    return _exa_extractor_class if _exa_extractor_class else None


def get_web_search_extractor(
    provider: Optional[str] = None,
    exa_api_key: Optional[str] = None,
) -> WebSearchExtractor:
    """
    Factory function to get configured web search extractor.
    
    Provider selection priority:
    1. Explicit provider parameter
    2. WEB_SEARCH_PROVIDER environment variable
    3. Default to "exa"
    
    @param provider: "exa" (optional, uses env var if not set)
    @param exa_api_key: Exa API key (optional, uses env var if not set)
    @return: Configured WebSearchExtractor instance
    @raises ValueError: If Exa provider is unavailable
    
    Usage:
        # Use default provider (exa) or env var
        extractor = get_web_search_extractor()
        
        # Pass credentials
        extractor = get_web_search_extractor(exa_api_key="...")
    """
    # Determine provider
    selected_provider = provider or os.getenv("WEB_SEARCH_PROVIDER", "exa").lower()
    
    logger.info(f"Initializing web search extractor: provider={selected_provider}")
    
    if selected_provider == "exa":
        ExaExtractor = _get_exa_class()
        if ExaExtractor:
            try:
                extractor = ExaExtractor(api_key=exa_api_key)
                if extractor.is_available:
                    logger.info("Using ExaExtractor as search provider")
                    return extractor
                else:
                    raise ValueError("Exa configured but not available")
            except Exception as e:
                logger.error(f"Failed to initialize Exa: {e}")
                raise ValueError(f"Exa search provider unavailable: {e}") from e
        else:
            raise ValueError("ExaExtractor not available - exa-py package not installed")
    
    raise ValueError(f"Unknown search provider: {selected_provider}. Only 'exa' is supported.")


__all__ = [
    # Base classes
    'WebSearchExtractor',
    'SearchResult',
    'SearchResponse',
    'EntityEnrichmentResult',
    # Factory
    'get_web_search_extractor',
    # Extractors
    'GooglePlacesExtractor',
    'SpotifyExtractor',
]
