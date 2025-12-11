"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors used by EnrichmentWithVision.
    Each extractor provides a clean interface to a specific external service.

Components:
    - WebSearchExtractor: Abstract base class for search providers
    - ExaExtractor: Primary search provider (Exa.ai semantic search)
    - GoogleCustomSearchExtractor: Fallback search provider (Google CSE)
    - GooglePlacesExtractor: Google Places API for venue information
    - SpotifyExtractor: Spotify API for music and artist data
    - get_web_search_extractor(): Factory for search provider selection

Design Principles:
    - Single responsibility: One extractor per API service
    - Consistent interfaces via abstract base classes
    - Environment-based provider selection
    - Automatic fallback if primary provider unavailable
"""

import logging
import os
from typing import Optional

from .base import WebSearchExtractor, SearchResult, SearchResponse, EntityEnrichmentResult
from .google_custom_search_extractor import GoogleCustomSearchExtractor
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
    google_cse_api_key: Optional[str] = None,
    google_cse_id: Optional[str] = None,
) -> WebSearchExtractor:
    """
    Factory function to get configured web search extractor.
    
    Provider selection priority:
    1. Explicit provider parameter
    2. WEB_SEARCH_PROVIDER environment variable
    3. Default to "exa"
    
    Falls back to Google CSE if primary provider is unavailable.
    
    @param provider: "exa" or "google_cse" (optional, uses env var if not set)
    @param exa_api_key: Exa API key (optional, uses env var if not set)
    @param google_cse_api_key: Google CSE API key (optional, uses env var if not set)
    @param google_cse_id: Google CSE ID (optional, uses env var if not set)
    @return: Configured WebSearchExtractor instance
    @raises ValueError: If no provider could be initialized
    
    Usage:
        # Use default provider (exa) or env var
        extractor = get_web_search_extractor()
        
        # Explicitly request provider
        extractor = get_web_search_extractor(provider="google_cse")
        
        # Pass credentials
        extractor = get_web_search_extractor(exa_api_key="...")
    """
    # Determine provider
    selected_provider = provider or os.getenv("WEB_SEARCH_PROVIDER", "exa").lower()
    
    logger.info(f"Initializing web search extractor: provider={selected_provider}")
    
    # Try primary provider
    if selected_provider == "exa":
        ExaExtractor = _get_exa_class()
        if ExaExtractor:
            try:
                extractor = ExaExtractor(api_key=exa_api_key)
                if extractor.is_available:
                    logger.info("Using ExaExtractor as primary search provider")
                    return extractor
                else:
                    logger.warning("Exa configured but not available, falling back...")
            except Exception as e:
                logger.warning(f"Failed to initialize Exa: {e}, falling back to Google CSE")
        else:
            logger.warning("ExaExtractor not available, falling back to Google CSE")
        
        # Fall back to Google CSE
        selected_provider = "google_cse"
    
    if selected_provider == "google_cse":
        try:
            extractor = GoogleCustomSearchExtractor(
                api_key=google_cse_api_key,
                cse_id=google_cse_id,
            )
            if extractor.is_available:
                logger.info("Using GoogleCustomSearchExtractor as search provider")
                return extractor
            else:
                raise ValueError("Google CSE configured but not available")
        except Exception as e:
            logger.error(f"Failed to initialize Google CSE: {e}")
            raise ValueError(f"No search provider available: {e}") from e
    
    raise ValueError(f"Unknown search provider: {selected_provider}")


__all__ = [
    # Base classes
    'WebSearchExtractor',
    'SearchResult',
    'SearchResponse',
    'EntityEnrichmentResult',
    # Factory
    'get_web_search_extractor',
    # Extractors
    'GoogleCustomSearchExtractor',
    'GooglePlacesExtractor',
    'SpotifyExtractor',
]
