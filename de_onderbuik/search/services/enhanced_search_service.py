"""
Enhanced Tavily client with intelligent query construction and multi-strategy search.

Combines the base Tavily client with LLM-powered query optimization and 
music-specific enrichment strategies.
"""
import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

from de_onderbuik.clients.api.tavily_api import TavilyClient, TavilySearchResult
from de_onderbuik.search.services.intelligent_query_builder import IntelligentQueryBuilder
from de_onderbuik.clients.llm.openrouter_client import OpenRouterClient
from de_onderbuik.search.core.domain_types import (
    SearchResult, ArtistEnrichment, VenueEnrichment, EnrichmentContext,
    BiographyData, GenreData, SocialMediaData, LocationData, CapacityData, 
    VenueTypeData, SearchSummary
)

logger = get_logger(__name__)


class EnhancedSearchService:
    """
    Enhanced search service with intelligent query construction and entity enrichment.
    
    Features:
    - LLM-powered query optimization via IntelligentQueryBuilder
    - Multi-strategy search (biography, genres, social media, etc.)
    - Domain-specific source targeting (Spotify, ESPN, LinkedIn, etc.)
    - Intelligent result synthesis and ranking
    - Uses TavilyClient for actual API calls
    """
    
    def __init__(self, api_key: str, llm_client: Optional[OpenRouterClient] = None):
        """
        Initialize the enhanced search service.
        
        Args:
            api_key: Tavily API key (passed to underlying TavilyClient)
            llm_client: OpenRouter client for LLM services
        """
        self.tavily_client = TavilyClient(api_key)
        self.query_builder = IntelligentQueryBuilder(llm_client)
        
        # Music-specific source priorities
        self.music_source_priorities = {
            'spotify.com': 1.0,
            'bandcamp.com': 0.95,
            'musicbrainz.org': 0.9,
            'last.fm': 0.85,
            'allmusic.com': 0.8,
            'discogs.com': 0.8,
            'wikipedia.org': 0.75,
            'instagram.com': 0.7,
            'youtube.com': 0.7,
            'soundcloud.com': 0.65
        }
        
        # Venue-specific source priorities
        self.venue_source_priorities = {
            'google.com/maps': 1.0,
            'foursquare.com': 0.95,
            'yelp.com': 0.9,
            'facebook.com': 0.85,
            'instagram.com': 0.8,
            'wikipedia.org': 0.75
        }
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self.tavily_client.__aenter__()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.tavily_client.__aexit__(exc_type, exc_val, exc_tb)
    
    async def enrich_artist_comprehensive(self, artist_name: str, 
                                        context: Optional[EnrichmentContext] = None) -> ArtistEnrichment:
        """
        Perform comprehensive artist enrichment using multiple strategies.
        
        Args:
            artist_name: Name of the artist
            context: Optional context (location, event info)
            
        Returns:
            Comprehensive artist enrichment data
        """
        logger.info(f"🎵 Starting comprehensive enrichment for artist: {artist_name}")
        
        # Build intelligent queries for different enrichment goals
        enrichment_goals = ['biography', 'genres', 'spotify', 'social', 'popularity']
        queries = await self.query_builder.build_enrichment_queries(
            entity_name=artist_name,
            entity_type='artist',
            context=context,
            enrichment_goals=enrichment_goals
        )
        
        # Also build source-specific queries
        music_sources = ['spotify', 'bandcamp', 'wikipedia', 'instagram', 'last.fm']
        source_queries = await self.query_builder.build_multi_source_queries(
            entity_name=artist_name,
            entity_type='artist',
            sources=music_sources,
            context=context
        )
        
        # Combine all queries
        all_queries = queries + source_queries
        
        # Execute searches in parallel with rate limiting
        search_results = await self._execute_parallel_searches(all_queries)
        
        # Synthesize results into structured enrichment data
        enrichment_data = await self._synthesize_artist_results(
            artist_name, search_results, context
        )
        
        logger.info(f"✅ Completed enrichment for {artist_name}: {len(search_results)} searches executed")
        
        return enrichment_data
    
    async def enrich_venue_comprehensive(self, venue_name: str,
                                       location: Optional[str] = None,
                                       context: Optional[EnrichmentContext] = None) -> VenueEnrichment:
        """
        Perform comprehensive venue enrichment.
        
        Args:
            venue_name: Name of the venue
            location: Location context
            context: Optional additional context
            
        Returns:
            Comprehensive venue enrichment data
        """
        logger.info(f"🏛️ Starting comprehensive enrichment for venue: {venue_name}")
        
        # Build intelligent queries for venue enrichment
        venue_context = context or {}
        if location:
            venue_context['location'] = location
        
        enrichment_goals = ['location', 'capacity', 'type', 'contact']
        queries = await self.query_builder.build_enrichment_queries(
            entity_name=venue_name,
            entity_type='venue',
            context=venue_context,
            enrichment_goals=enrichment_goals
        )
        
        # Execute searches
        search_results = await self._execute_parallel_searches(queries)
        
        # Synthesize results
        enrichment_data = await self._synthesize_venue_results(
            venue_name, location, search_results, venue_context
        )
        
        logger.info(f"✅ Completed venue enrichment for {venue_name}")
        
        return enrichment_data
    
    async def _execute_parallel_searches(self, queries: List[Dict[str, str]]) -> Dict[str, List[Dict[str, Any]]]:
        """Execute multiple search queries in parallel with rate limiting."""
        search_results = {}
        priority_batches = self._group_queries_by_priority(queries)
        
        for batch in priority_batches:
            if batch:
                batch_results = await self._execute_batch_queries(batch)
                self._merge_batch_results(batch, batch_results, search_results)
        
        return search_results
    
    def _group_queries_by_priority(self, queries: List[Dict[str, str]]) -> List[List[Dict[str, str]]]:
        """Group queries by priority for batch execution."""
        high_priority = [q for q in queries if q.get('priority') == 'high']
        medium_priority = [q for q in queries if q.get('priority') == 'medium']
        low_priority = [q for q in queries if q.get('priority') == 'low']
        return [high_priority, medium_priority, low_priority]
    
    async def _execute_batch_queries(self, batch: List[Dict[str, str]]) -> List[Any]:
        """Execute a batch of queries with rate limiting."""
        batch_tasks = []
        for query_info in batch:
            task = self._execute_single_search(query_info)
            batch_tasks.append(task)
            await asyncio.sleep(0.5)  # Rate limiting delay
        
        return await asyncio.gather(*batch_tasks, return_exceptions=True)
    
    def _merge_batch_results(self, batch: List[Dict[str, str]], batch_results: List[Any], 
                           search_results: Dict[str, List[Dict[str, Any]]]) -> None:
        """Merge batch results into the main search results dictionary."""
        for query_info, results in zip(batch, batch_results):
            if isinstance(results, Exception):
                logger.warning(f"Search failed for {query_info['goal']}: {results}")
                results = []
            
            goal = query_info['goal']
            if goal not in search_results:
                search_results[goal] = []
            search_results[goal].extend(results)
    
    async def _execute_single_search(self, query_info: Dict[str, str]) -> List[Dict[str, Any]]:
        """Execute a single search query."""
        try:
            query = query_info['query']
            max_results = 5  # Limit results per query to manage volume
            
            results = await self.tavily_client.search_async(query, max_results)
            
            # Add metadata to results
            for result in results:
                result['query_goal'] = query_info['goal']
                result['query_priority'] = query_info.get('priority', 'medium')
                result['source_priority'] = self._calculate_source_priority(
                    result.get('url', ''), query_info['goal']
                )
            
            return results
            
        except Exception as e:
            logger.error(f"Single search failed: {e}")
            return []
    
    def _calculate_source_priority(self, url: str, goal: str) -> float:
        """Calculate priority score for a source URL."""
        if not url:
            return 0.5
        
        # Check music-specific sources
        for domain, priority in self.music_source_priorities.items():
            if domain in url.lower():
                return priority
        
        # Check venue-specific sources if it's a venue goal
        if goal in ['location', 'capacity', 'type', 'contact']:
            for domain, priority in self.venue_source_priorities.items():
                if domain in url.lower():
                    return priority
        
        # Default priority
        return 0.6
    
    async def _synthesize_artist_results(self, artist_name: str,
                                       search_results: Dict[str, List[Dict[str, Any]]],
                                       context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Synthesize search results into structured artist enrichment data.
        
        Args:
            artist_name: Name of the artist
            search_results: Raw search results by goal
            context: Optional context information
            
        Returns:
            Structured artist enrichment data
        """
        enrichment = {
            'name': artist_name,
            'enrichment_timestamp': datetime.now().isoformat(),
            'enrichment_method': 'enhanced_tavily_llm',
            'search_summary': {
                'total_searches': sum(len(results) for results in search_results.values()),
                'search_goals': list(search_results.keys())
            }
        }
        
        # Extract structured data from results
        biography_data = self._extract_biography_data(search_results.get('biography', []))
        genre_data = self._extract_genre_data(search_results.get('genres', []))
        spotify_data = self._extract_spotify_data(search_results.get('spotify', []) + 
                                                 search_results.get('spotify_profile', []))
        social_data = self._extract_social_data(search_results.get('social', []) + 
                                               search_results.get('instagram_profile', []))
        
        # Merge all data
        enrichment.update({
            'biography': biography_data.get('biography', ''),
            'genres': genre_data.get('genres', []),
            'spotify_id': spotify_data.get('spotify_id'),
            'spotify_url': spotify_data.get('spotify_url'),
            'instagram_handle': social_data.get('instagram_handle'),
            'popularity_score': self._calculate_popularity_score(search_results),
            'source_urls': self._collect_source_urls(search_results),
            'confidence_score': self._calculate_confidence_score(search_results)
        })
        
        return enrichment
    
    async def _synthesize_venue_results(self, venue_name: str, location: str,
                                      search_results: Dict[str, List[Dict[str, Any]]],
                                      context: Dict[str, Any]) -> Dict[str, Any]:
        """Synthesize venue search results."""
        enrichment = {
            'name': venue_name,
            'location': location,
            'enrichment_timestamp': datetime.now().isoformat(),
            'enrichment_method': 'enhanced_tavily_llm',
            'search_summary': {
                'total_searches': sum(len(results) for results in search_results.values()),
                'search_goals': list(search_results.keys())
            }
        }
        
        # Extract venue-specific data
        location_data = self._extract_location_data(search_results.get('location', []))
        capacity_data = self._extract_capacity_data(search_results.get('capacity', []))
        type_data = self._extract_venue_type_data(search_results.get('type', []))
        
        enrichment.update({
            'address': location_data.get('address', ''),
            'coordinates': location_data.get('coordinates'),
            'capacity': capacity_data.get('capacity'),
            'venue_type': type_data.get('venue_type', 'unknown'),
            'source_urls': self._collect_source_urls(search_results),
            'confidence_score': self._calculate_confidence_score(search_results)
        })
        
        return enrichment
    
    def _extract_biography_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract biography information from search results."""
        biography_sources = []
        
        for result in results:
            content = result.get('content', '')
            title = result.get('title', '')
            url = result.get('url', '')
            
            # Look for biographical content
            if any(keyword in content.lower() or keyword in title.lower() 
                   for keyword in ['formed', 'band', 'biography', 'history', 'members']):
                biography_sources.append({
                    'content': content,
                    'url': url,
                    'source_priority': result.get('source_priority', 0.5)
                })
        
        # Select best biography source
        if biography_sources:
            best_source = max(biography_sources, key=lambda x: x['source_priority'])
            return {'biography': best_source['content'], 'biography_source': best_source['url']}
        
        return {'biography': ''}
    
    def _extract_genre_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract genre information from search results."""
        genre_keywords = ['indie', 'rock', 'pop', 'electronic', 'jazz', 'classical', 
                         'punk', 'metal', 'folk', 'alternative', 'experimental']
        
        found_genres = set()
        
        for result in results:
            content = (result.get('content', '') + ' ' + result.get('title', '')).lower()
            
            for genre in genre_keywords:
                if genre in content:
                    found_genres.add(genre.title())
        
        return {'genres': list(found_genres)}
    
    def _extract_spotify_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract Spotify information from search results."""
        for result in results:
            url = result.get('url', '')
            if 'open.spotify.com/artist/' in url:
                # Extract Spotify ID from URL
                spotify_id = url.split('open.spotify.com/artist/')[1].split('?')[0]
                return {
                    'spotify_id': spotify_id,
                    'spotify_url': url
                }
        
        return {}
    
    def _extract_social_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract social media information from search results."""
        social_data = {}
        
        for result in results:
            url = result.get('url', '')
            
            if 'instagram.com/' in url:
                # Extract Instagram handle
                handle = url.split('instagram.com/')[1].split('/')[0].split('?')[0]
                social_data['instagram_handle'] = handle
            elif 'twitter.com/' in url or 'x.com/' in url:
                # Extract Twitter handle
                if 'twitter.com/' in url:
                    handle = url.split('twitter.com/')[1].split('/')[0].split('?')[0]
                else:
                    handle = url.split('x.com/')[1].split('/')[0].split('?')[0]
                social_data['twitter_handle'] = handle
        
        return social_data
    
    def _extract_location_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract location data from venue search results."""
        # This would need more sophisticated parsing in practice
        return {'address': '', 'coordinates': None}
    
    def _extract_capacity_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract capacity data from venue search results."""
        return {'capacity': None}
    
    def _extract_venue_type_data(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract venue type from search results."""
        return {'venue_type': 'unknown'}
    
    def _calculate_popularity_score(self, search_results: Dict[str, List[Dict[str, Any]]]) -> float:
        """Calculate popularity score based on search result quality and sources."""
        total_score = 0.0
        total_results = 0
        
        for goal, results in search_results.items():
            for result in results:
                source_priority = result.get('source_priority', 0.5)
                search_score = result.get('score', 0.5)
                total_score += source_priority * search_score
                total_results += 1
        
        return total_score / total_results if total_results > 0 else 0.0
    
    def _collect_source_urls(self, search_results: Dict[str, List[Dict[str, Any]]]) -> List[str]:
        """Collect all unique source URLs."""
        urls = set()
        
        for results in search_results.values():
            for result in results:
                if result.get('url'):
                    urls.add(result['url'])
        
        return list(urls)
    
    def _calculate_confidence_score(self, search_results: Dict[str, List[Dict[str, Any]]]) -> float:
        """Calculate overall confidence score for enrichment."""
        if not search_results:
            return 0.0
        
        # Base confidence on number of successful searches and result quality
        successful_searches = sum(1 for results in search_results.values() if results)
        total_searches = len(search_results)
        
        search_success_rate = successful_searches / total_searches if total_searches > 0 else 0.0
        
        # Factor in source quality
        quality_score = self._calculate_popularity_score(search_results)
        
        # Combine scores
        confidence = (search_success_rate * 0.7) + (quality_score * 0.3)
        
        return min(1.0, confidence)
    
    async def cleanup(self):
        """Clean up resources."""
        if self.tavily_client:
            await self.tavily_client.close()