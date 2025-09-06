"""
External Services Module - Centralized External API Management

This module provides comprehensive external service integration with
configuration management, cost tracking, and resilience patterns.

Components:
    - ServiceConfiguration: Environment-based API configuration
    - ServiceRegistry: Central service management and coordination
    - CostManager: Budget tracking and cost optimization
    - Providers: Individual API service implementations

Architecture:
    ServiceRegistry coordinates all providers, enforcing rate limits,
    cost budgets, and health monitoring with automatic fallback chains.

Usage:
    from de_onderbuik_v4.core.services import ServiceRegistry
    
    # Get configured registry
    registry = ServiceRegistry.get_instance()
    
    # Execute enrichment with fallback
    result = await registry.execute_enrichment_with_fallback(
        enrichment_type="venue_enrichment",
        entity_name="Paradiso Amsterdam"
    )
"""

from .service_config import (
    ServiceConfiguration,
    GoogleKGConfig,
    GooglePlacesConfig,
    TavilyConfig,
    OpenRouterConfig,
    OpenAIConfig,
    ConfigurationFactory,
    TavilySearchDepth,
    TavilyTopic
)

from .service_registry import (
    ServiceRegistry,
    ServiceHealth,
    ServiceStatus,
    RegistryStats,
    RegistryFactory,
    ENRICHMENT_FALLBACK_CHAINS
)

from .cost_manager import (
    CostManager,
    CostRecord,
    ServiceBudget,
    CostSummary
)

from .providers import (
    TavilyProvider,
    GoogleKGProvider,
    GooglePlacesProvider,
    TavilySearchRequest,
    TavilySearchResult,
    EventResearchResult,
    KGEntity,
    EntityEnrichmentResult,
    PlaceDetails,
    VenueEnrichmentResult
)

__all__ = [
    # Configuration
    'ServiceConfiguration',
    'GoogleKGConfig',
    'GooglePlacesConfig', 
    'TavilyConfig',
    'OpenRouterConfig',
    'OpenAIConfig',
    'ConfigurationFactory',
    'TavilySearchDepth',
    'TavilyTopic',
    
    # Registry and management
    'ServiceRegistry',
    'ServiceHealth',
    'ServiceStatus',
    'RegistryStats',
    'RegistryFactory',
    'ENRICHMENT_FALLBACK_CHAINS',
    
    # Cost management
    'CostManager',
    'CostRecord',
    'ServiceBudget',
    'CostSummary',
    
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
