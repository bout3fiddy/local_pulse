"""
Service Providers - External API Service Implementations

This package contains implementations for all external service providers
used in the enrichment pipeline, following best practices for each API.

Components:
    - TavilyProvider: Deep web research following Tavily best practices
    - GoogleKGProvider: Entity enrichment via Knowledge Graph (free)
    - GooglePlacesProvider: Venue details via Places API (paid)

Usage:
    from de_onderbuik_v4.core.services.providers import TavilyProvider, GoogleKGProvider

    # Initialize with configuration
    tavily = TavilyProvider(tavily_config)
    google_kg = GoogleKGProvider(kg_config)

    # Use for enrichment
    event_research = await tavily.research_event(title, date, venue)
    entity_data = await google_kg.enrich_entity(entity_name, entity_type)
"""

from .google_kg_provider import EntityEnrichmentResult, GoogleKGProvider, KGEntity
from .google_places_provider import GooglePlacesProvider, PlaceDetails, VenueEnrichmentResult
from .tavily_provider import (
    EventResearchResult,
    TavilyProvider,
    TavilySearchRequest,
    TavilySearchResult,
)

__all__ = [
    # Providers
    'TavilyProvider',
    'GoogleKGProvider',
    'GooglePlacesProvider',

    # Data models
    'TavilySearchRequest',
    'TavilySearchResult',
    'EventResearchResult',
    'KGEntity',
    'EntityEnrichmentResult',
    'PlaceDetails',
    'VenueEnrichmentResult'
]
