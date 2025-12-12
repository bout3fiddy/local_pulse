"""
Web Search Extractor Base Class - Abstract Interface for Search Providers

Purpose:
    Defines the abstract interface for web search extractors.
    Both ExaExtractor and GoogleCustomSearchExtractor implement this interface.
    
Design:
    - Abstract methods define the required contract
    - Dataclasses define standardized response formats
    - Factory function selects provider based on configuration
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class SearchResult:
    """
    Standardized search result from any provider.
    
    @param url: URL of the result
    @param title: Title of the page
    @param snippet: Short text snippet (Google) or full text (Exa)
    @param published_date: Publication date if available
    @param author: Author if available
    @param domain: Domain name (e.g., "instagram.com")
    @param score: Relevance score if provided by provider
    """
    url: str
    title: str
    snippet: str = ""
    published_date: Optional[str] = None
    author: Optional[str] = None
    domain: str = ""
    score: Optional[float] = None
    full_text: Optional[str] = None  # Exa provides this
    summary: Optional[str] = None    # Exa can provide this


@dataclass
class EntityEnrichmentResult:
    """
    Standardized entity enrichment result.
    
    This is the output format for search_with_ai_synthesis().
    Both providers must return data in this format.
    """
    query: str
    entity_name: str
    provider: str  # "exa" or "google_cse"
    
    # Entity data
    entity: Dict[str, Any] = field(default_factory=dict)
    # Expected keys: name, entity_type, confidence, description, social_media, enrichment_data
    
    # Search metadata
    search_metadata: Dict[str, Any] = field(default_factory=dict)
    # Expected keys: timestamp, sources_analyzed, information_richness, confidence_level
    
    # AI summary
    ai_generated_summary: Dict[str, Any] = field(default_factory=dict)
    # Expected keys: content, type, word_count
    
    # Raw results for debugging
    raw_search_results: Dict[str, Any] = field(default_factory=dict)
    
    # Cost tracking
    cost_breakdown: Dict[str, float] = field(default_factory=dict)


@dataclass  
class SearchResponse:
    """
    Standardized search response from any provider.
    """
    query: str
    provider: str
    results: List[SearchResult] = field(default_factory=list)
    total_results: int = 0
    response_time: float = 0.0
    cost: float = 0.0
    raw_response: Dict[str, Any] = field(default_factory=dict)


class WebSearchExtractor(ABC):
    """
    Abstract base class for web search extractors.
    
    Implementations:
        - ExaExtractor: Primary provider using Exa.ai
        - GoogleCustomSearchExtractor: Fallback using Google CSE
    
    Usage:
        extractor = get_web_search_extractor()  # Returns configured provider
        results = extractor.search("query")
        enriched = extractor.search_with_ai_synthesis("query", "Entity Name", "Artist")
    """
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return provider identifier ('exa' or 'google_cse')."""
        pass
    
    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Check if provider is properly configured and available."""
        pass
    
    @abstractmethod
    def search(
        self,
        query: str,
        num_results: int = 10,
        location_hint: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        **kwargs
    ) -> SearchResponse:
        """
        Execute basic search query.
        
        @param query: Search query string
        @param num_results: Number of results to return
        @param location_hint: Location context for geo-targeting
        @param poster_id: Poster ID for cost tracking
        @param run_id: Run ID for cost tracking
        @param stage: Stage name for cost tracking
        @return: SearchResponse with standardized results
        """
        pass
    
    @abstractmethod
    def search_with_ai_synthesis(
        self,
        query: str,
        entity_name: str,
        entity_type: str = "Unknown",
        num_results: int = 10,
        location_hint: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        **kwargs
    ) -> EntityEnrichmentResult:
        """
        Search and synthesize results into entity enrichment format.
        
        This is the main method used by deep_enrichment.py.
        
        @param query: Search query string
        @param entity_name: Name of entity being enriched
        @param entity_type: Type of entity (Artist, Venue, etc.)
        @param num_results: Number of results to return
        @param location_hint: Location context for disambiguation
        @param poster_id: Poster ID for cost tracking
        @param run_id: Run ID for cost tracking
        @param stage: Stage name for cost tracking
        @return: EntityEnrichmentResult with enriched entity data
        """
        pass

