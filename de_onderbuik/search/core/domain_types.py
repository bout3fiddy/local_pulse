"""
Domain types for search and enrichment operations.

Replaces generic Dict[str, Any] usage with proper typed domain models.
Following bacterial code principles: single responsibility, proper types.
"""
from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from datetime import datetime


@dataclass
class SearchResult:
    """Represents a single search result with proper typing."""
    title: str
    url: str
    content: str
    score: float
    published_date: Optional[str] = None
    source_priority: float = 0.5
    query_goal: Optional[str] = None
    query_priority: str = 'medium'
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SearchResult':
        """Create SearchResult from dictionary data."""
        return cls(
            title=data.get('title', ''),
            url=data.get('url', ''),
            content=data.get('content', ''),
            score=float(data.get('score', 0.0)),
            published_date=data.get('published_date'),
            source_priority=data.get('source_priority', 0.5),
            query_goal=data.get('query_goal'),
            query_priority=data.get('query_priority', 'medium')
        )


@dataclass
class EnrichmentContext:
    """Context information for entity enrichment."""
    location: Optional[str] = None
    event_type: Optional[str] = None
    additional_info: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.additional_info is None:
            self.additional_info = {}


@dataclass
class QueryInfo:
    """Information about a search query."""
    query: str
    goal: str
    priority: str = 'medium'
    source: Optional[str] = None
    
    def to_dict(self) -> Dict[str, str]:
        """Convert to dictionary for backwards compatibility."""
        result = {
            'query': self.query,
            'goal': self.goal,
            'priority': self.priority
        }
        if self.source:
            result['source'] = self.source
        return result


@dataclass 
class ArtistEnrichment:
    """Structured artist enrichment data."""
    name: str
    biography: str = ''
    genres: List[str] = None
    spotify_id: Optional[str] = None
    spotify_url: Optional[str] = None
    instagram_handle: Optional[str] = None
    twitter_handle: Optional[str] = None
    popularity_score: float = 0.0
    source_urls: List[str] = None
    confidence_score: float = 0.0
    enrichment_timestamp: Optional[str] = None
    enrichment_method: str = 'enhanced_tavily_llm'
    
    def __post_init__(self):
        if self.genres is None:
            self.genres = []
        if self.source_urls is None:
            self.source_urls = []
        if self.enrichment_timestamp is None:
            self.enrichment_timestamp = datetime.now().isoformat()


@dataclass
class VenueEnrichment:
    """Structured venue enrichment data."""
    name: str
    location: Optional[str] = None
    address: str = ''
    coordinates: Optional[Dict[str, float]] = None
    capacity: Optional[int] = None
    venue_type: str = 'unknown'
    source_urls: List[str] = None
    confidence_score: float = 0.0
    enrichment_timestamp: Optional[str] = None
    enrichment_method: str = 'enhanced_tavily_llm'
    
    def __post_init__(self):
        if self.source_urls is None:
            self.source_urls = []
        if self.enrichment_timestamp is None:
            self.enrichment_timestamp = datetime.now().isoformat()


@dataclass
class SearchSummary:
    """Summary of search execution."""
    total_searches: int
    search_goals: List[str]
    successful_searches: int = 0
    failed_searches: int = 0
    execution_time_seconds: float = 0.0
    
    def __post_init__(self):
        if self.successful_searches == 0 and self.failed_searches == 0:
            # Calculate based on total if not provided
            self.successful_searches = self.total_searches


@dataclass
class EnrichmentRequest:
    """Request for entity enrichment."""
    entity_name: str
    entity_type: str
    context: Optional[EnrichmentContext] = None
    enrichment_goals: List[str] = None
    max_results_per_query: int = 5
    
    def __post_init__(self):
        if self.enrichment_goals is None:
            self.enrichment_goals = []
        if self.context is None:
            self.context = EnrichmentContext()


@dataclass
class BiographyData:
    """Biography information extracted from search results."""
    biography: str
    biography_source: Optional[str] = None
    confidence: float = 0.0


@dataclass
class GenreData:
    """Genre information extracted from search results.""" 
    genres: List[str]
    confidence: float = 0.0
    
    def __post_init__(self):
        if not self.genres:
            self.genres = []


@dataclass
class SocialMediaData:
    """Social media information extracted from search results."""
    instagram_handle: Optional[str] = None
    twitter_handle: Optional[str] = None
    facebook_page: Optional[str] = None
    youtube_channel: Optional[str] = None
    official_website: Optional[str] = None


@dataclass
class LocationData:
    """Location information for venues."""
    address: str = ''
    coordinates: Optional[Dict[str, float]] = None
    city: Optional[str] = None
    country: Optional[str] = None
    confidence: float = 0.0


@dataclass
class CapacityData:
    """Capacity information for venues."""
    capacity: Optional[int] = None
    capacity_range: Optional[str] = None  # e.g., "500-1000"
    confidence: float = 0.0


@dataclass
class VenueTypeData:
    """Venue type classification."""
    venue_type: str = 'unknown'
    subcategory: Optional[str] = None
    confidence: float = 0.0