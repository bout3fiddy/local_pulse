"""
Builder patterns for complex search and enrichment objects.

Implements bacterial code principles: clean APIs, single responsibility.
Following taste-police suggestions for proper construction patterns.
"""
from typing import List, Optional, Dict, Any
from de_onderbuik.search.core.domain_types import (
    EnrichmentRequest, EnrichmentContext, QueryInfo, 
    ArtistEnrichment, VenueEnrichment
)


class EnrichmentRequestBuilder:
    """Builder for creating enrichment requests with fluent API."""
    
    def __init__(self, entity_name: str, entity_type: str):
        self._entity_name = entity_name
        self._entity_type = entity_type
        self._context: Optional[EnrichmentContext] = None
        self._enrichment_goals: List[str] = []
        self._max_results_per_query = 5
    
    def with_context(self, context: EnrichmentContext) -> 'EnrichmentRequestBuilder':
        """Add enrichment context."""
        self._context = context
        return self
    
    def with_location(self, location: str) -> 'EnrichmentRequestBuilder':
        """Add location context (creates or updates context)."""
        if self._context is None:
            self._context = EnrichmentContext(location=location)
        else:
            self._context.location = location
        return self
    
    def with_event_type(self, event_type: str) -> 'EnrichmentRequestBuilder':
        """Add event type context."""
        if self._context is None:
            self._context = EnrichmentContext(event_type=event_type)
        else:
            self._context.event_type = event_type
        return self
    
    def with_goals(self, *goals: str) -> 'EnrichmentRequestBuilder':
        """Add enrichment goals."""
        self._enrichment_goals.extend(goals)
        return self
    
    def with_max_results(self, max_results: int) -> 'EnrichmentRequestBuilder':
        """Set maximum results per query."""
        self._max_results_per_query = max_results
        return self
    
    def build(self) -> EnrichmentRequest:
        """Build the enrichment request."""
        return EnrichmentRequest(
            entity_name=self._entity_name,
            entity_type=self._entity_type,
            context=self._context,
            enrichment_goals=self._enrichment_goals.copy(),
            max_results_per_query=self._max_results_per_query
        )


class QueryInfoBuilder:
    """Builder for creating query information objects."""
    
    def __init__(self, query: str, goal: str):
        self._query = query
        self._goal = goal
        self._priority = 'medium'
        self._source: Optional[str] = None
    
    def with_priority(self, priority: str) -> 'QueryInfoBuilder':
        """Set query priority (high, medium, low)."""
        if priority not in ['high', 'medium', 'low']:
            raise ValueError(f"Invalid priority: {priority}")
        self._priority = priority
        return self
    
    def with_source(self, source: str) -> 'QueryInfoBuilder':
        """Set the source/platform for the query."""
        self._source = source
        return self
    
    def high_priority(self) -> 'QueryInfoBuilder':
        """Mark as high priority query."""
        return self.with_priority('high')
    
    def low_priority(self) -> 'QueryInfoBuilder':
        """Mark as low priority query."""
        return self.with_priority('low')
    
    def build(self) -> QueryInfo:
        """Build the query info object."""
        return QueryInfo(
            query=self._query,
            goal=self._goal,
            priority=self._priority,
            source=self._source
        )


class ArtistEnrichmentBuilder:
    """Builder for creating artist enrichment data."""
    
    def __init__(self, name: str):
        self._name = name
        self._biography = ''
        self._genres: List[str] = []
        self._spotify_id: Optional[str] = None
        self._spotify_url: Optional[str] = None
        self._instagram_handle: Optional[str] = None
        self._twitter_handle: Optional[str] = None
        self._popularity_score = 0.0
        self._source_urls: List[str] = []
        self._confidence_score = 0.0
        self._enrichment_method = 'enhanced_tavily_llm'
    
    def with_biography(self, biography: str) -> 'ArtistEnrichmentBuilder':
        """Add artist biography."""
        self._biography = biography
        return self
    
    def with_genres(self, *genres: str) -> 'ArtistEnrichmentBuilder':
        """Add music genres."""
        self._genres.extend(genres)
        return self
    
    def with_spotify(self, spotify_id: str, spotify_url: str) -> 'ArtistEnrichmentBuilder':
        """Add Spotify information."""
        self._spotify_id = spotify_id
        self._spotify_url = spotify_url
        return self
    
    def with_social_media(self, instagram: Optional[str] = None, 
                         twitter: Optional[str] = None) -> 'ArtistEnrichmentBuilder':
        """Add social media handles."""
        if instagram:
            self._instagram_handle = instagram
        if twitter:
            self._twitter_handle = twitter
        return self
    
    def with_popularity(self, score: float) -> 'ArtistEnrichmentBuilder':
        """Add popularity score."""
        self._popularity_score = max(0.0, min(1.0, score))  # Clamp to 0-1
        return self
    
    def with_sources(self, *urls: str) -> 'ArtistEnrichmentBuilder':
        """Add source URLs."""
        self._source_urls.extend(urls)
        return self
    
    def with_confidence(self, score: float) -> 'ArtistEnrichmentBuilder':
        """Set confidence score."""
        self._confidence_score = max(0.0, min(1.0, score))  # Clamp to 0-1
        return self
    
    def with_method(self, method: str) -> 'ArtistEnrichmentBuilder':
        """Set enrichment method."""
        self._enrichment_method = method
        return self
    
    def build(self) -> ArtistEnrichment:
        """Build the artist enrichment object."""
        return ArtistEnrichment(
            name=self._name,
            biography=self._biography,
            genres=self._genres.copy(),
            spotify_id=self._spotify_id,
            spotify_url=self._spotify_url,
            instagram_handle=self._instagram_handle,
            twitter_handle=self._twitter_handle,
            popularity_score=self._popularity_score,
            source_urls=self._source_urls.copy(),
            confidence_score=self._confidence_score,
            enrichment_method=self._enrichment_method
        )


class VenueEnrichmentBuilder:
    """Builder for creating venue enrichment data."""
    
    def __init__(self, name: str):
        self._name = name
        self._location: Optional[str] = None
        self._address = ''
        self._coordinates: Optional[Dict[str, float]] = None
        self._capacity: Optional[int] = None
        self._venue_type = 'unknown'
        self._source_urls: List[str] = []
        self._confidence_score = 0.0
        self._enrichment_method = 'enhanced_tavily_llm'
    
    def with_location(self, location: str) -> 'VenueEnrichmentBuilder':
        """Add general location."""
        self._location = location
        return self
    
    def with_address(self, address: str) -> 'VenueEnrichmentBuilder':
        """Add specific address."""
        self._address = address
        return self
    
    def with_coordinates(self, lat: float, lng: float) -> 'VenueEnrichmentBuilder':
        """Add GPS coordinates."""
        self._coordinates = {'latitude': lat, 'longitude': lng}
        return self
    
    def with_capacity(self, capacity: int) -> 'VenueEnrichmentBuilder':
        """Add venue capacity."""
        self._capacity = capacity
        return self
    
    def with_type(self, venue_type: str) -> 'VenueEnrichmentBuilder':
        """Set venue type."""
        self._venue_type = venue_type
        return self
    
    def with_sources(self, *urls: str) -> 'VenueEnrichmentBuilder':
        """Add source URLs."""
        self._source_urls.extend(urls)
        return self
    
    def with_confidence(self, score: float) -> 'VenueEnrichmentBuilder':
        """Set confidence score."""
        self._confidence_score = max(0.0, min(1.0, score))
        return self
    
    def build(self) -> VenueEnrichment:
        """Build the venue enrichment object."""
        return VenueEnrichment(
            name=self._name,
            location=self._location,
            address=self._address,
            coordinates=self._coordinates,
            capacity=self._capacity,
            venue_type=self._venue_type,
            source_urls=self._source_urls.copy(),
            confidence_score=self._confidence_score,
            enrichment_method=self._enrichment_method
        )


# Factory functions for builder creation
def build_enrichment_request(entity_name: str, entity_type: str) -> EnrichmentRequestBuilder:
    """Create an enrichment request builder."""
    return EnrichmentRequestBuilder(entity_name, entity_type)


def build_query(query: str, goal: str) -> QueryInfoBuilder:
    """Create a query info builder."""
    return QueryInfoBuilder(query, goal)


def build_artist_enrichment(name: str) -> ArtistEnrichmentBuilder:
    """Create an artist enrichment builder."""
    return ArtistEnrichmentBuilder(name)


def build_venue_enrichment(name: str) -> VenueEnrichmentBuilder:
    """Create a venue enrichment builder."""
    return VenueEnrichmentBuilder(name)