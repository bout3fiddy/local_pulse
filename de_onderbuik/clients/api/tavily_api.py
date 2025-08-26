"""
Tavily API client for web search and enrichment services.

This module provides a dedicated client for interacting with Tavily's
search API for entity enrichment and web research.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from urllib.parse import quote

import aiohttp
from de_onderbuik.utils.cache_manager import CacheManager
from de_onderbuik.utils.cost_tracker import cost_tracker

logger = get_logger(__name__)


class TavilySearchResult:
    """Represents a single search result from Tavily."""
    
    def __init__(self, data: Dict[str, Any]):
        self.title = data.get('title', '')
        self.url = data.get('url', '')
        self.content = data.get('content', '')
        self.score = float(data.get('score', 0.0))
        self.published_date = data.get('published_date')
        self.raw_data = data
    
    def __repr__(self):
        return f"TavilySearchResult(title='{self.title[:50]}...', score={self.score})"


class TavilyClient:
    """
    Client for Tavily search API.
    
    Handles entity enrichment through web search with intelligent caching,
    rate limiting, and result optimization.
    """
    
    def __init__(self, api_key: str, session: Optional[aiohttp.ClientSession] = None):
        """
        Initialize the Tavily client.
        
        Args:
            api_key: Tavily API key
            session: Optional shared aiohttp session
        """
        self.api_key = api_key
        self.base_url = "https://api.tavily.com"
        self._session = session
        self._owns_session = session is None
        
        # Cache for search results (1 hour TTL for web content)
        self.search_cache = CacheManager(
            collection_name='tavily_search_cache', 
            ttl_days=1/24  # 1 hour expressed as fraction of day
        )
        
        # Rate limiting: Max 60 requests per minute
        self._request_timestamps = []
        self._max_requests_per_minute = 60
        
        # Search configuration
        self.default_config = {
            'search_depth': 'basic',  # basic or advanced
            'max_results': 10,
            'include_answer': True,
            'include_raw_content': False,
            'include_domains': [],
            'exclude_domains': []
        }
    
    async def __aenter__(self):
        """Async context manager entry."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._owns_session and self._session:
            await self._session.close()
            self._session = None
    
    async def search_entity(self, entity_name: str, entity_type: str, 
                          location: Optional[str] = None,
                          max_results: int = 5) -> List[TavilySearchResult]:
        """
        Search for information about a specific entity.
        
        Args:
            entity_name: Name of the entity (venue, artist, etc.)
            entity_type: Type of entity ('venue', 'artist', 'event')
            location: Optional location context for search
            max_results: Maximum number of results to return
            
        Returns:
            List of search results ranked by relevance
        """
        # Build optimized search query
        query = self._build_entity_query(entity_name, entity_type, location)
        
        # Check cache first
        cache_key = f"entity_{entity_type}_{hash(query)}_{max_results}"
        cached_results = self.search_cache.get(cache_key)
        
        if cached_results:
            logger.info(f"💾 Using cached search results for: {entity_name}")
            return [TavilySearchResult(result) for result in cached_results]
        
        # Perform search
        search_results = await self._search(
            query=query,
            max_results=max_results,
            search_depth='basic'
        )
        
        if search_results:
            # Cache the raw results
            raw_results = [result.raw_data for result in search_results]
            self.search_cache.set(cache_key, raw_results)
            
            logger.info(f"🔍 Found {len(search_results)} results for {entity_name}")
        else:
            logger.warning(f"⚠️ No search results found for {entity_name}")
        
        return search_results
    
    async def search_venue_info(self, venue_name: str, location: Optional[str] = None) -> Dict[str, Any]:
        """
        Search for comprehensive venue information.
        
        Args:
            venue_name: Name of the venue
            location: Optional location context
            
        Returns:
            Structured venue information
        """
        # Search for basic venue info
        basic_results = await self.search_entity(venue_name, 'venue', location, max_results=5)
        
        # Search for address/maps info specifically
        maps_query = f'"{venue_name}" address location'
        if location:
            maps_query += f' {location}'
        
        maps_results = await self._search(
            query=maps_query,
            max_results=3,
            include_domains=['google.com', 'maps.google.com', 'foursquare.com']
        )
        
        # Combine and structure results
        venue_info = {
            'name': venue_name,
            'location': location,
            'search_results': {
                'basic': [r.raw_data for r in basic_results],
                'maps': [r.raw_data for r in maps_results] if maps_results else []
            },
            'confidence': self._calculate_venue_confidence(basic_results, maps_results or []),
            'timestamp': datetime.now().isoformat()
        }
        
        return venue_info
    
    async def search_artist_info(self, artist_name: str) -> Dict[str, Any]:
        """
        Search for comprehensive artist information.
        
        Args:
            artist_name: Name of the artist/performer
            
        Returns:
            Structured artist information
        """
        # Search for general artist info
        general_results = await self.search_entity(artist_name, 'artist', max_results=5)
        
        # Search for social media presence specifically
        social_query = f'"{artist_name}" music instagram youtube spotify'
        social_results = await self._search(
            query=social_query,
            max_results=3,
            include_domains=['instagram.com', 'youtube.com', 'spotify.com', 'soundcloud.com']
        )
        
        # Combine and structure results
        artist_info = {
            'name': artist_name,
            'search_results': {
                'general': [r.raw_data for r in general_results],
                'social': [r.raw_data for r in social_results] if social_results else []
            },
            'confidence': self._calculate_artist_confidence(general_results, social_results or []),
            'timestamp': datetime.now().isoformat()
        }
        
        return artist_info
    
    async def _search(self, query: str, max_results: int = 10, 
                     search_depth: str = 'basic',
                     include_domains: Optional[List[str]] = None,
                     exclude_domains: Optional[List[str]] = None) -> List[TavilySearchResult]:
        """Perform a raw Tavily search."""
        if not self._validate_search_prerequisites():
            return []
        
        await self._check_rate_limit()
        payload = self._build_search_payload(query, max_results, search_depth, 
                                           include_domains, exclude_domains)
        
        try:
            return await self._execute_search_request(payload)
        except Exception as e:
            logger.error(f"Tavily search error: {e}")
            return []
    
    def _validate_search_prerequisites(self) -> bool:
        """Validate that search can be performed."""
        if not self.api_key:
            logger.warning("No Tavily API key configured")
            return False
        return True
    
    def _build_search_payload(self, query: str, max_results: int, search_depth: str,
                             include_domains: Optional[List[str]], 
                             exclude_domains: Optional[List[str]]) -> Dict[str, Any]:
        """Build the search payload for Tavily API."""
        payload = {
            'api_key': self.api_key,
            'query': query,
            'search_depth': search_depth,
            'max_results': max_results,
            'include_answer': self.default_config['include_answer'],
            'include_raw_content': self.default_config['include_raw_content']
        }
        
        if include_domains:
            payload['include_domains'] = include_domains
        if exclude_domains:
            payload['exclude_domains'] = exclude_domains
            
        return payload
    
    async def _execute_search_request(self, payload: Dict[str, Any]) -> List[TavilySearchResult]:
        """Execute the search request and process response."""
        session = await self._get_session()
        
        async with session.post(
            f"{self.base_url}/search",
            json=payload,
            timeout=aiohttp.ClientTimeout(total=30)
        ) as response:
            return await self._process_search_response(response)
    
    async def _process_search_response(self, response) -> List[TavilySearchResult]:
        """Process the search response from Tavily API."""
        if response.status == 200:
            return await self._handle_successful_response(response)
        elif response.status == 429:
            return await self._handle_rate_limit_response()
        else:
            return await self._handle_error_response(response)
    
    async def _handle_successful_response(self, response) -> List[TavilySearchResult]:
        """Handle successful search response."""
        data = await response.json()
        results = data.get('results', [])
        
        search_results = [TavilySearchResult(result) for result in results]
        search_results.sort(key=lambda x: x.score, reverse=True)
        
        self._request_timestamps.append(datetime.now())
        
        # Track cost for this search
        cost_tracker.track_tavily_search(
            search_count=1,
            metadata={
                'results_count': len(search_results)
            }
        )
        
        return search_results
    
    async def _handle_rate_limit_response(self) -> List[TavilySearchResult]:
        """Handle rate limit exceeded response."""
        logger.warning("Tavily API rate limit exceeded")
        await asyncio.sleep(60)
        return []
    
    async def _handle_error_response(self, response) -> List[TavilySearchResult]:
        """Handle error response from API."""
        error_text = await response.text()
        logger.error(f"Tavily search failed {response.status}: {error_text}")
        return []
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create an aiohttp session."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session
    
    async def _check_rate_limit(self):
        """Check and enforce rate limiting."""
        now = datetime.now()
        
        # Remove timestamps older than 1 minute
        cutoff = now - timedelta(minutes=1)
        self._request_timestamps = [ts for ts in self._request_timestamps if ts > cutoff]
        
        # If we're at the limit, wait
        if len(self._request_timestamps) >= self._max_requests_per_minute:
            oldest_request = min(self._request_timestamps)
            wait_time = 61 - (now - oldest_request).total_seconds()
            
            if wait_time > 0:
                logger.info(f"Rate limit reached, waiting {wait_time:.1f} seconds")
                await asyncio.sleep(wait_time)
    
    def _build_entity_query(self, entity_name: str, entity_type: str, 
                           location: Optional[str] = None) -> str:
        """
        Build an optimized search query for an entity.
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity
            location: Optional location context
            
        Returns:
            Optimized search query string
        """
        # Base query with entity name in quotes for exact match
        query = f'"{entity_name}"'
        
        # Add context based on entity type
        if entity_type == 'venue':
            query += ' venue location address'
            if location:
                query += f' {location}'
        elif entity_type == 'artist':
            query += ' music artist band musician'
        elif entity_type == 'event':
            query += ' event concert show performance'
        
        return query
    
    def _calculate_venue_confidence(self, basic_results: List[TavilySearchResult], 
                                  maps_results: List[TavilySearchResult]) -> float:
        """Calculate confidence score for venue search results."""
        if not basic_results and not maps_results:
            return 0.0
        
        # Base confidence from result count and scores
        basic_score = sum(r.score for r in basic_results) / len(basic_results) if basic_results else 0.0
        maps_score = sum(r.score for r in maps_results) / len(maps_results) if maps_results else 0.0
        
        # Boost confidence if we have maps results (more reliable for venues)
        if maps_results:
            confidence = (basic_score * 0.6) + (maps_score * 0.4) + 0.1
        else:
            confidence = basic_score * 0.8
        
        return min(1.0, confidence)
    
    def _calculate_artist_confidence(self, general_results: List[TavilySearchResult], 
                                   social_results: List[TavilySearchResult]) -> float:
        """Calculate confidence score for artist search results."""
        if not general_results and not social_results:
            return 0.0
        
        # Base confidence from result count and scores
        general_score = sum(r.score for r in general_results) / len(general_results) if general_results else 0.0
        social_score = sum(r.score for r in social_results) / len(social_results) if social_results else 0.0
        
        # Boost confidence if we have social media results
        if social_results:
            confidence = (general_score * 0.7) + (social_score * 0.3) + 0.1
        else:
            confidence = general_score * 0.8
        
        return min(1.0, confidence)
    
    def get_usage_stats(self) -> Dict[str, Any]:
        """Get client usage statistics."""
        recent_requests = len([
            ts for ts in self._request_timestamps 
            if datetime.now() - ts < timedelta(minutes=1)
        ])
        
        return {
            'requests_last_minute': recent_requests,
            'rate_limit': self._max_requests_per_minute,
            'cache_stats': {
                'cache_collection': self.search_cache.collection_name,
                'ttl_hours': getattr(self.search_cache, 'ttl_hours', 1)
            }
        }
    
    async def search_async(self, query: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Perform a simple async search and return raw results.
        
        Args:
            query: Search query string
            max_results: Maximum number of results
            
        Returns:
            List of raw search result dictionaries
        """
        search_results = await self._search(query, max_results)
        return [result.raw_data for result in search_results]
    
    async def clear_cache(self):
        """Clear the search result cache."""
        # Note: CacheManager doesn't have a clear method, would need to implement
        logger.info("Cache clearing requested (not implemented in CacheManager)")
    
    async def close(self):
        """Close the aiohttp session if we own it."""
        if self._owns_session and self._session:
            await self._session.close()
            self._session = None