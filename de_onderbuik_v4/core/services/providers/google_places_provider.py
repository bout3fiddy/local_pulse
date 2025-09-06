"""
Google Places Provider - Venue Details Enrichment

Purpose:
    Enriches venue information with detailed data from Google Places
    including ratings, hours, contact info, and accessibility.

Critical Components:
    - GooglePlacesProvider: Main API client
    - PlaceSearch: Finds place ID from name
    - DetailsFetcher: Gets comprehensive details
    - CostCalculator: Tracks field-based costs

Navigation Guide:
    1. Start with enrich_venue() for main flow
    2. See find_place() for place ID resolution
    3. Check get_place_details() for detailed information
    4. Review calculate_request_cost() for cost tracking

Design Decisions:
    - Two-step process: search then details
    - Field limiting for cost control ($0.017 base)
    - 7-day cache for venue stability
    - Trade-off: Completeness vs. cost

Dependencies:
    - Used by: EnrichmentPipeline
    - Depends on: google-maps-services, service_config
    - External: Google Places API

Example Usage:
    provider = GooglePlacesProvider(places_config)
    venue_data = await provider.enrich_venue(
        venue_name="Paradiso",
        location="Amsterdam"
    )

Performance Notes:
    - Search latency: 200-800ms
    - Details latency: 300-1000ms
    - Rate limit: 5 requests/second
    - Cost: $0.017 base + field costs
"""

import asyncio
import aiohttp
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
from dataclasses import dataclass, field

from ..service_config import GooglePlacesConfig
from ...resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from ...observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class PlaceDetails:
    """Google Places venue details."""
    place_id: str
    name: str
    formatted_address: str
    location: Dict[str, float] = field(default_factory=dict)  # lat, lng
    rating: Optional[float] = None
    user_ratings_total: Optional[int] = None
    price_level: Optional[int] = None  # 0-4 scale
    opening_hours: Dict[str, Any] = field(default_factory=dict)
    website: Optional[str] = None
    phone: Optional[str] = None
    photos: List[str] = field(default_factory=list)
    types: List[str] = field(default_factory=list)
    wheelchair_accessible: Optional[bool] = None

@dataclass
class VenueEnrichmentResult:
    """Complete venue enrichment result."""
    venue_name: str
    place_details: Optional[PlaceDetails] = None
    confidence: float = 0.0
    source: str = "google_places"
    cost_usd: float = 0.0
    cached: bool = False
    search_query: str = ""

# ============================================================================
# FIELD COST MAPPING
# ============================================================================

# Google Places API field costs (as of 2024)
FIELD_COSTS = {
    # Basic fields (included in base cost)
    'place_id': 0.0,
    'name': 0.0,
    'formatted_address': 0.0,
    'geometry': 0.0,
    'types': 0.0,
    
    # Contact fields
    'formatted_phone_number': 0.003,
    'international_phone_number': 0.003,
    'website': 0.003,
    
    # Atmosphere fields
    'rating': 0.003,
    'user_ratings_total': 0.003,
    'price_level': 0.003,
    
    # Hours fields
    'opening_hours': 0.003,
    'current_opening_hours': 0.003,
    
    # Photos
    'photos': 0.007,
    
    # Reviews (expensive)
    'reviews': 0.017
}

# ============================================================================
# GOOGLE PLACES PROVIDER
# ============================================================================

class GooglePlacesProvider:
    """
    Google Places API provider for venue enrichment.
    
    Provides detailed venue information with cost optimization
    and intelligent field selection.
    """

    def __init__(self, config: GooglePlacesConfig):
        """
        Initialize Google Places provider.
        
        @param config: Google Places configuration
        @type config: GooglePlacesConfig
        """
        self.config = config
        self.find_place_url = "https://maps.googleapis.com/maps/api/place/findplacefromtext/json"
        self.details_url = "https://maps.googleapis.com/maps/api/place/details/json"
        
        # Circuit breaker for resilience
        cb_config = CircuitBreakerConfig(
            failure_threshold=3,
            recovery_timeout=60,
            timeout=config.timeout
        )
        self.circuit_breaker = CircuitBreaker(f"google_places_provider", cb_config)
        
        # Rate limiting
        self._last_request_time = 0.0
        self._request_interval = 1.0 / config.rate_limit
        
        # Usage tracking
        self.usage_stats = {
            "requests_made": 0,
            "places_found": 0,
            "total_cost": 0.0,
            "cache_hits": 0,
            "errors": 0
        }

    async def enrich_venue(self, 
                         venue_name: str, 
                         location: Optional[str] = None) -> VenueEnrichmentResult:
        """
        Enrich venue with Places data.
        
        @param venue_name: Venue name
        @type venue_name: str
        @param location: Location hint for search
        @type location: Optional[str]
        @return: Venue enrichment result
        @rtype: VenueEnrichmentResult
        """
        if not self.config.enabled:
            logger.warning("Google Places provider disabled")
            return VenueEnrichmentResult(venue_name=venue_name)

        # Build search query
        search_query = venue_name
        if location:
            search_query = f"{venue_name} {location}"

        try:
            # Step 1: Find place ID
            place_id = await self.find_place(search_query)
            
            if not place_id:
                logger.info(f"No place found for: {search_query}")
                return VenueEnrichmentResult(
                    venue_name=venue_name,
                    search_query=search_query,
                    confidence=0.0
                )

            # Step 2: Get detailed information
            place_details = await self.get_place_details(place_id, self.config.fields)
            
            if not place_details:
                logger.warning(f"No details found for place ID: {place_id}")
                return VenueEnrichmentResult(
                    venue_name=venue_name,
                    search_query=search_query,
                    confidence=0.0
                )

            # Calculate confidence based on name match
            confidence = self._calculate_venue_confidence(place_details, venue_name)
            
            # Calculate cost
            cost = self.calculate_request_cost(self.config.fields)

            result = VenueEnrichmentResult(
                venue_name=venue_name,
                place_details=place_details,
                confidence=confidence,
                cost_usd=cost,
                search_query=search_query
            )

            # Update usage stats
            self.usage_stats["requests_made"] += 2  # Find + Details
            self.usage_stats["places_found"] += 1
            self.usage_stats["total_cost"] += cost

            logger.info(
                f"Venue enriched via Google Places: {venue_name}",
                extra={
                    "venue_name": venue_name,
                    "place_id": place_id,
                    "confidence": confidence,
                    "cost_usd": cost
                }
            )

            return result

        except Exception as e:
            logger.error(f"Google Places enrichment failed: {e}", exc_info=True)
            self.usage_stats["errors"] += 1
            
            return VenueEnrichmentResult(
                venue_name=venue_name,
                search_query=search_query,
                confidence=0.0
            )

    async def find_place(self, query: str) -> Optional[str]:
        """
        Find place ID from name/address.
        
        @param query: Search query
        @type query: str
        @return: Place ID or None
        @rtype: Optional[str]
        """
        # Rate limiting
        await self._enforce_rate_limit()

        params = {
            'input': query,
            'inputtype': 'textquery',
            'fields': 'place_id,name,formatted_address',
            'key': self._get_api_key()
        }

        # Execute with circuit breaker
        async def _make_request():
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.find_place_url,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=self.config.timeout)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        candidates = data.get('candidates', [])
                        if candidates:
                            return candidates[0].get('place_id')
                    else:
                        error_text = await response.text()
                        raise aiohttp.ClientError(f"Places Find API error {response.status}: {error_text}")
                    return None

        return await self.circuit_breaker.call(_make_request)

    async def get_place_details(self, place_id: str, fields: List[str]) -> Optional[PlaceDetails]:
        """
        Get detailed place information.
        
        @param place_id: Google Places place ID
        @type place_id: str
        @param fields: Fields to retrieve
        @type fields: List[str]
        @return: Place details or None
        @rtype: Optional[PlaceDetails]
        """
        # Rate limiting
        await self._enforce_rate_limit()

        params = {
            'place_id': place_id,
            'fields': ','.join(fields),
            'key': self._get_api_key()
        }

        # Execute with circuit breaker
        async def _make_request():
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.details_url,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=self.config.timeout)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        result = data.get('result', {})
                        if result:
                            return self._parse_place_details(result, place_id)
                    else:
                        error_text = await response.text()
                        raise aiohttp.ClientError(f"Places Details API error {response.status}: {error_text}")
                    return None

        return await self.circuit_breaker.call(_make_request)

    def calculate_request_cost(self, fields: List[str]) -> float:
        """
        Calculate cost based on requested fields.
        
        @param fields: List of requested fields
        @type fields: List[str]
        @return: Total cost in USD
        @rtype: float
        """
        base_cost = self.config.cost_per_request  # $0.017
        field_cost = sum(FIELD_COSTS.get(field, 0.003) for field in fields)
        return base_cost + field_cost

    def _parse_place_details(self, result: Dict[str, Any], place_id: str) -> PlaceDetails:
        """Parse Google Places details response."""
        # Extract location
        location = {}
        geometry = result.get('geometry', {})
        if geometry:
            loc = geometry.get('location', {})
            location = {
                'lat': loc.get('lat', 0.0),
                'lng': loc.get('lng', 0.0)
            }

        # Extract opening hours
        opening_hours = {}
        hours_data = result.get('opening_hours', {})
        if hours_data:
            opening_hours = {
                'open_now': hours_data.get('open_now'),
                'periods': hours_data.get('periods', []),
                'weekday_text': hours_data.get('weekday_text', [])
            }

        # Extract photos
        photos = []
        photo_data = result.get('photos', [])
        for photo in photo_data[:3]:  # Limit to 3 photos
            photo_ref = photo.get('photo_reference')
            if photo_ref:
                photos.append(f"https://maps.googleapis.com/maps/api/place/photo?photoreference={photo_ref}&maxwidth=400&key={self._get_api_key()}")

        return PlaceDetails(
            place_id=place_id,
            name=result.get('name', ''),
            formatted_address=result.get('formatted_address', ''),
            location=location,
            rating=result.get('rating'),
            user_ratings_total=result.get('user_ratings_total'),
            price_level=result.get('price_level'),
            opening_hours=opening_hours,
            website=result.get('website'),
            phone=result.get('formatted_phone_number'),
            photos=photos,
            types=result.get('types', []),
            wheelchair_accessible=result.get('wheelchair_accessible_entrance')
        )

    def _calculate_venue_confidence(self, place_details: PlaceDetails, original_name: str) -> float:
        """Calculate confidence based on venue match quality."""
        # Name similarity
        name_similarity = self._calculate_name_similarity(place_details.name, original_name)
        
        # Data completeness bonus
        completeness = 0.0
        if place_details.rating:
            completeness += 0.1
        if place_details.formatted_address:
            completeness += 0.1
        if place_details.opening_hours:
            completeness += 0.1
        if place_details.website:
            completeness += 0.1
        if place_details.phone:
            completeness += 0.1

        confidence = (name_similarity * 0.7) + (completeness * 0.3)
        return min(confidence, 1.0)

    def _calculate_name_similarity(self, place_name: str, query_name: str) -> float:
        """Calculate name similarity for confidence scoring."""
        place_words = set(place_name.lower().split())
        query_words = set(query_name.lower().split())
        
        if not query_words:
            return 0.0
        
        # Jaccard similarity
        intersection = len(place_words & query_words)
        union = len(place_words | query_words)
        
        return intersection / union if union > 0 else 0.0

    async def _enforce_rate_limit(self) -> None:
        """Enforce rate limiting between requests."""
        current_time = asyncio.get_event_loop().time()
        time_since_last = current_time - self._last_request_time
        
        if time_since_last < self._request_interval:
            sleep_time = self._request_interval - time_since_last
            await asyncio.sleep(sleep_time)
        
        self._last_request_time = asyncio.get_event_loop().time()

    def _get_api_key(self) -> str:
        """Get API key from service account or environment."""
        if self.config.api_key and self.config.api_key.endswith('.json'):
            # Service account file - would need to extract API key
            # For now, we'll use environment variable
            import os
            return os.getenv('GOOGLE_PLACES_API_KEY', '')
        
        return self.config.api_key or ''

    def get_usage_stats(self) -> Dict[str, Any]:
        """
        Get provider usage statistics.
        
        @return: Usage statistics
        @rtype: Dict[str, Any]
        """
        return {
            **self.usage_stats,
            "rate_limit": self.config.rate_limit,
            "circuit_breaker_state": self.circuit_breaker.state,
            "average_cost_per_request": (
                self.usage_stats["total_cost"] / max(self.usage_stats["requests_made"], 1)
            ),
            "cache_ttl": self.config.cache_ttl
        }
