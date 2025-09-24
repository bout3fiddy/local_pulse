"""
Enrichment Service Contracts - Interface Definitions for Text Enrichment

Purpose:
    Defines the core contracts and protocols for the text enrichment system.
    These interfaces establish clear boundaries between components and ensure
    loose coupling while maintaining type safety and clear expectations.

Critical Components:
    - EntityExtractor: Protocol for entity detection and classification
    - EnrichmentProvider: Protocol for data enrichment services
    - EnrichmentFormatter: Protocol for output formatting
    - EnrichmentOrchestrator: Protocol for workflow coordination
    - Data models for entities, enrichment data, and configurations

Navigation Guide:
    1. Start with EntityData and EnrichmentData models for data structures
    2. EntityExtractor protocol defines entity detection interface
    3. EnrichmentProvider protocol defines enrichment service interface
    4. EnrichmentOrchestrator protocol defines the main workflow interface
    5. Configuration classes define service parameters

Design Decisions:
    - Protocol-based design for maximum flexibility and testability
    - Typed data structures for clear contracts and validation
    - Separate concerns: extraction, enrichment, formatting, orchestration
    - Error handling through optional returns and explicit error types
    - Configuration as explicit data structures, not hidden globals

Dependencies:
    - Used by: All enrichment service implementations
    - Depends on: typing, abc, dataclasses
    - External: None (pure interface definitions)

Example Usage:
    from enrichment.contracts import EntityExtractor, EnrichmentProvider
    
    class MyExtractor(EntityExtractor):
        def extract_entities(self, text: str) -> List[EntityData]:
            # Implementation
            pass

Performance Notes:
    - Protocols have zero runtime overhead
    - Data classes use __slots__ for memory efficiency
    - Optional types allow graceful degradation
"""

from typing import Protocol, Optional, List, Dict, Any, Union
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from datetime import datetime


# ============================================================================
# DATA MODELS - Core data structures for enrichment system
# ============================================================================

@dataclass
class EntityData:
    """
    Structured entity information extracted from text.
    
    Represents a single entity (artist, venue, event, etc.) with metadata
    about its type, context, and confidence.
    """
    name: str
    entity_type: str  # 'performer', 'venue', 'event', 'entity', etc.
    context: str
    confidence: float = 1.0
    source: str = "text_extraction"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LocationData:
    """Location information extracted from text."""
    venue: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    area: Optional[str] = None
    country: Optional[str] = None
    coordinates: Optional[tuple[float, float]] = None


@dataclass
class EnrichmentData:
    """
    Comprehensive enrichment data from all sources.

    Contains all enrichment information organized by source type,
    with metadata about the enrichment process.
    """
    spotify: Dict[str, Any] = field(default_factory=dict)
    knowledge_graph: Dict[str, Any] = field(default_factory=dict)
    places: Dict[str, Any] = field(default_factory=dict)
    web_search: Dict[str, Any] = field(default_factory=dict)
    website_content: Dict[str, Any] = field(default_factory=dict)
    social_media: Dict[str, Any] = field(default_factory=dict)
    location: Optional[LocationData] = None

    # Processing metadata
    processing_time: float = 0.0
    total_api_calls: int = 0
    total_cost: float = 0.0
    extraction_timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class EnrichmentConfig:
    """Configuration for enrichment services."""
    max_entities: int = 10
    max_places: int = 5
    max_web_results: int = 3
    timeout_seconds: float = 30.0
    enable_progress: bool = False
    store_enrichment_data: bool = False  # Flag to capture enrichment data
    
    # API-specific limits (increased to show all data)
    spotify_search_limit: int = 20  # Increased to show all artists
    kg_search_limit: int = 20       # Increased to show all entities
    web_search_limit: int = 10      # Increased to show more results
    places_search_limit: int = 10   # Increased to show more venues
    
    def validate(self) -> None:
        """Validate configuration values."""
        assert self.max_entities > 0, "max_entities must be positive"
        assert self.max_places > 0, "max_places must be positive"
        assert self.max_web_results > 0, "max_web_results must be positive"
        assert self.timeout_seconds > 0, "timeout_seconds must be positive"


# ============================================================================
# CORE PROTOCOLS - Interface contracts for enrichment components
# ============================================================================

class EntityExtractor(Protocol):
    """
    Protocol for entity extraction services.
    
    Defines the interface for extracting and classifying entities from raw text.
    Implementations should focus on identifying performers, venues, events, etc.
    """
    
    def extract_entities(self, text: str) -> List[EntityData]:
        """
        Extract structured entities from raw text.
        
        @param text: Raw text to analyze for entities
        @return: List of extracted entities with metadata
        """
        ...
    
    def extract_location(self, text: str) -> Optional[LocationData]:
        """
        Extract location information from text.
        
        @param text: Raw text to analyze for location data
        @return: Location information or None if not found
        """
        ...
    
    def extract_entities_from_website(self, content: str) -> List[EntityData]:
        """
        Extract entities from website content.
        
        @param content: Website content in markdown format
        @return: List of extracted entities from web content
        """
        ...


class EnrichmentProvider(Protocol):
    """
    Protocol for enrichment data providers.
    
    Defines the interface for services that enrich entity data with
    additional information from external sources.
    """
    
    def is_available(self) -> bool:
        """Check if the enrichment provider is available and configured."""
        ...
    
    def enrich_entities(
        self, 
        entities: List[EntityData], 
        config: EnrichmentConfig
    ) -> Dict[str, Any]:
        """
        Enrich entities with additional data.
        
        @param entities: List of entities to enrich
        @param config: Enrichment configuration
        @return: Dictionary of enrichment data keyed by entity name
        """
        ...
    
    def get_provider_name(self) -> str:
        """Get the name of this enrichment provider."""
        ...


class URLContentExtractor(Protocol):
    """Protocol for extracting content from URLs."""
    
    def extract_urls(self, text: str) -> List[str]:
        """Extract URLs from text."""
        ...
    
    def extract_content(self, urls: List[str]) -> str:
        """Extract content from URLs."""
        ...


class EnrichmentFormatter(Protocol):
    """
    Protocol for enrichment result formatting.
    
    Defines the interface for formatting enriched data into various output formats.
    """
    
    def format_enrichment(
        self,
        original_text: str,
        entities: List[EntityData],
        enrichment_data: EnrichmentData,
        config: EnrichmentConfig
    ) -> str:
        """
        Format enrichment results into structured text output.
        
        @param original_text: Original input text
        @param entities: Extracted entities
        @param enrichment_data: All enrichment data
        @param config: Configuration used for enrichment
        @return: Formatted enrichment text
        """
        ...


class EnrichmentFilter(Protocol):
    """Protocol for filtering and curating enrichment data."""
    
    def filter_enrichment_data(
        self,
        original_text: str,
        enrichment_data: EnrichmentData
    ) -> EnrichmentData:
        """
        Filter and curate enrichment data to remove irrelevant information.
        
        @param original_text: Original poster text for context
        @param enrichment_data: Raw enrichment data to filter
        @return: Filtered enrichment data
        """
        ...


class EnrichmentOrchestrator(Protocol):
    """
    Protocol for enrichment workflow orchestration.
    
    Defines the main interface for coordinating the entire enrichment process
    from entity extraction through final formatting.
    """
    
    def enrich_text(
        self,
        raw_text: str,
        config: Optional[EnrichmentConfig] = None
    ) -> str:
        """
        Orchestrate complete text enrichment workflow.
        
        @param raw_text: Raw text to enrich
        @param config: Optional configuration (uses defaults if None)
        @return: Enriched text with comprehensive context
        """
        ...
    
    def get_available_providers(self) -> List[str]:
        """Get list of available enrichment providers."""
        ...


# ============================================================================
# ERROR TYPES - Structured error handling
# ============================================================================

class EnrichmentError(Exception):
    """Base exception for enrichment-related errors."""
    
    def __init__(self, message: str, provider: Optional[str] = None):
        super().__init__(message)
        self.provider = provider


class EntityExtractionError(EnrichmentError):
    """Raised when entity extraction fails."""
    pass


class EnrichmentProviderError(EnrichmentError):
    """Raised when an enrichment provider fails."""
    pass


class EnrichmentConfigurationError(EnrichmentError):
    """Raised when enrichment configuration is invalid."""
    pass


# ============================================================================
# UTILITY TYPES - Helper types for type safety
# ============================================================================

# Type aliases for common data structures
EntityName = str
ProviderName = str
EnrichmentResult = Dict[EntityName, Any]
ProviderResults = Dict[ProviderName, EnrichmentResult]

# Union types for flexible API design
TextInput = Union[str, List[str]]
EntityInput = Union[EntityData, List[EntityData]]
ConfigInput = Union[EnrichmentConfig, Dict[str, Any], None]
