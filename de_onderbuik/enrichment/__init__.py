"""
Enrichment Module - Modular Text Enrichment System

Purpose:
    Provides a clean, modular interface for text enrichment with separation
    of concerns following the Pragmatic Resilience Architecture principles.
    Exposes main components and factory functions for easy integration.

Critical Components:
    - EnrichmentOrchestrator: Main workflow coordination
    - EntityExtractor: Entity detection and classification
    - EnrichmentProviders: External data source integrations
    - EnrichmentFilter: Data curation and filtering
    - EnrichmentFormatter: Output formatting and structuring

Navigation Guide:
    1. Use create_text_enricher() for quick setup with defaults
    2. Use individual components for custom configurations
    3. All contracts defined in contracts module
    4. Provider implementations in providers module
    5. Main orchestration in orchestrator module

Design Decisions:
    - Factory pattern for easy setup and configuration
    - Protocol-based design for maximum flexibility
    - Separation of concerns across focused modules
    - Clear interfaces between all components
    - Graceful degradation when services unavailable

Dependencies:
    - Used by: Main application and CLI interfaces
    - Depends on: All enrichment submodules
    - External: Various APIs through provider abstractions

Example Usage:
    from de_onderbuik.enrichment import create_text_enricher
    
    enricher = create_text_enricher()
    enriched_text = enricher.enrich_text("RADIOHEAD LIVE AT ZIGGO DOME")

Performance Notes:
    - Factory setup time: <100ms
    - Memory overhead: <5MB for all components
    - Modular design allows selective loading of providers
"""

import logging
import os
from typing import Optional, List
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# OpenRouterClient imported where needed to avoid circular imports
from de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
from de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor
from de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor
from de_onderbuik.extractors.tavily_extractor import TavilyExtractor
from de_onderbuik.scrapers.firecrawl_scraper import FirecrawlScraper

from de_onderbuik.enrichment.contracts import (
    EnrichmentOrchestrator, EnrichmentConfig,
    EntityData, EnrichmentData, LocationData
)
from de_onderbuik.enrichment.entity_extraction import OpenRouterEntityExtractor
from de_onderbuik.enrichment.providers import (
    SpotifyEnrichmentProvider, GoogleKGEnrichmentProvider,
    GooglePlacesEnrichmentProvider,
    URLContentProvider, SocialMediaEnrichmentProvider
)
from de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
from de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
from de_onderbuik.enrichment.orchestrator import TextEnrichmentOrchestrator

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# FACTORY FUNCTIONS - Easy setup and configuration
# ============================================================================

def create_text_enricher(
    openrouter_api_key: Optional[str] = None,
    openrouter_model: Optional[str] = None,
    google_kg_api_key: Optional[str] = None,
    google_places_api_key: Optional[str] = None,
    tavily_api_key: Optional[str] = None,
    spotify_client_id: Optional[str] = None,
    spotify_client_secret: Optional[str] = None,
    timeout: float = 30.0
) -> EnrichmentOrchestrator:
    """
    Create a complete text enrichment orchestrator with all providers.
    
    Factory function that initializes all components and wires them together
    following the dependency injection pattern for clean separation of concerns.
    
    @param openrouter_api_key: OpenRouter API key for LLM operations
    @param openrouter_model: OpenRouter model name
    @param google_kg_api_key: Google Knowledge Graph API key
    @param google_places_api_key: Google Places API key
    @param tavily_api_key: Tavily API key for web search
    @param spotify_client_id: Spotify API Client ID
    @param spotify_client_secret: Spotify API Client Secret
    @param timeout: Request timeout in seconds
    @return: Fully configured enrichment orchestrator
    """
    logger.info("Creating text enrichment orchestrator with all providers")
    
    # Initialize extractors
    openrouter_client = None
    try:
        from de_onderbuik.core.openrouter import OpenRouterClient
        openrouter_client = OpenRouterClient(
            api_key=openrouter_api_key,
            model=openrouter_model,
            timeout=timeout
        )
    except Exception as e:
        error_msg = f"OpenRouter client initialization failed: {e}"
        logger.error(error_msg)
        logger.error("This is a critical error that prevents venue validation from working properly.")
        logger.error("Please ensure OPENROUTER_API_KEY and MULTIMODAL_MODEL environment variables are set correctly.")
        raise SystemExit(f"CRITICAL: {error_msg}") from e
    
    spotify_extractor = None
    try:
        spotify_extractor = SpotifyExtractor(
            client_id=spotify_client_id,
            client_secret=spotify_client_secret,
            timeout=timeout
        )
    except Exception as e:
        logger.warning(f"Spotify extractor initialization failed: {e}")
    
    kg_extractor = None
    try:
        kg_extractor = GoogleKGExtractor(
            api_key=google_kg_api_key,
            timeout=timeout
        )
    except Exception as e:
        logger.warning(f"Google KG extractor initialization failed: {e}")
    
    places_extractor = None
    try:
        places_extractor = GooglePlacesExtractor(
            api_key=google_places_api_key,
            timeout=timeout
        )
    except Exception as e:
        logger.warning(f"Google Places extractor initialization failed: {e}")
    
    # tavily_extractor = None  # Commented out - replaced with Google CSE
    # try:
    #     tavily_extractor = TavilyExtractor(api_key=tavily_api_key)
    # except Exception as e:
    #     logger.warning(f"Tavily extractor initialization failed: {e}")
    
    # Replace Tavily with Google Custom Search + Gemini
    google_cse_extractor = None
    try:
        from de_onderbuik.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor
        google_cse_extractor = GoogleCustomSearchExtractor()
        logger.info("Google Custom Search extractor initialized successfully")
    except Exception as e:
        logger.warning(f"Google CSE extractor initialization failed: {e}")
    
    # Create entity extractor
    entity_extractor = OpenRouterEntityExtractor(openrouter_client)
    
    # Create enrichment providers
    providers = []
    
    if spotify_extractor:
        providers.append(SpotifyEnrichmentProvider(spotify_extractor))
    
    if kg_extractor:
        providers.append(GoogleKGEnrichmentProvider(kg_extractor))
    
    if places_extractor:
        providers.append(GooglePlacesEnrichmentProvider(places_extractor, openrouter_client))

    # Add social media enrichment provider using Google CSE + Gemini
    if google_cse_extractor and google_cse_extractor.ai_synthesis_available:
        from de_onderbuik.enrichment.providers import GoogleCSESocialMediaEnrichmentProvider
        providers.append(GoogleCSESocialMediaEnrichmentProvider(google_cse_extractor))

    # Disabled FirecrawlWebEnrichmentProvider to avoid scraping unsupported sites like LinkedIn
    # from web search results. URLContentProvider handles poster URLs separately.
    # if tavily_extractor:
    #     providers.append(FirecrawlWebEnrichmentProvider(tavily_extractor))

    # Create URL content provider using Google CSE (commented out for now)
    # url_provider = URLContentProvider(google_cse_extractor) if google_cse_extractor else None
    url_provider = None  # Disable URL content provider for now
    
    # Create filter and formatter
    enrichment_filter = RuleBasedEnrichmentFilter()
    enrichment_formatter = ComprehensiveEnrichmentFormatter()
    
    # Create and return orchestrator
    orchestrator = TextEnrichmentOrchestrator(
        entity_extractor=entity_extractor,
        enrichment_providers=providers,
        enrichment_filter=enrichment_filter,
        enrichment_formatter=enrichment_formatter,
        url_content_provider=url_provider
    )
    
    available_providers = orchestrator.get_available_providers()
    logger.info(f"Text enricher created with {len(available_providers)} providers: {available_providers}")
    
    return orchestrator


# ============================================================================
# CONVENIENCE FUNCTION - Backward compatibility
# ============================================================================

def enrich_text(
    raw_text: str,
    max_entities: int = 10,
    display_progress: bool = False
) -> str:
    """
    Convenience function for simple text enrichment with default configuration.
    
    @param raw_text: Raw text to enrich
    @param max_entities: Maximum entities to extract and enrich
    @param display_progress: Whether to show progress indicators
    @return: Enriched text with comprehensive context
    """
    config = EnrichmentConfig(
        max_entities=max_entities,
        enable_progress=display_progress
    )
    
    enricher = create_text_enricher()
    return enricher.enrich_text(raw_text, config)


# ============================================================================
# EXPORTS - Public API
# ============================================================================

__all__ = [
    # Main interfaces
    'create_text_enricher',
    'enrich_text',
    
    # Data models
    'EntityData',
    'EnrichmentData', 
    'LocationData',
    'EnrichmentConfig',
    
    # Core components (for advanced usage)
    'TextEnrichmentOrchestrator',
    'OpenRouterEntityExtractor',
    'SpotifyEnrichmentProvider',
    'GoogleKGEnrichmentProvider',
    'GooglePlacesEnrichmentProvider',
    # 'FirecrawlWebEnrichmentProvider',  # Disabled to avoid scraping unsupported sites
    'RuleBasedEnrichmentFilter',
    'ComprehensiveEnrichmentFormatter',
]
