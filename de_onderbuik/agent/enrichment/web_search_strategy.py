"""
Web search strategy using Tavily for entity enrichment.

This strategy performs web searches to gather information about entities
and returns raw search results for further processing.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.enrichment.strategies import BaseEnrichmentStrategy, StrategyExecutionError
from de_onderbuik.clients.search import TavilyClient

logger = logging.getLogger(__name__)


class TavilySearchStrategy(BaseEnrichmentStrategy):
    """
    Enrichment strategy that uses Tavily web search to gather information.
    
    This strategy constructs intelligent search queries based on entity names
    and context, then performs web searches to collect relevant information.
    """
    
    def __init__(self, api_key: Optional[str] = None, max_results: int = 5):
        """
        Initialize the Tavily search strategy.
        
        Args:
            api_key: Tavily API key (if None, will use mock results)
            max_results: Maximum number of search results to return
        """
        self.api_key = api_key
        self.max_results = max_results
        
        # Search statistics
        self._search_stats = {
            'total_searches': 0,
            'successful_searches': 0,
            'failed_searches': 0,
            'cache_hits': 0
        }
    
    @property
    def strategy_name(self) -> str:
        """Return the strategy name identifier."""
        return 'web_search'
    
    def get_required_context_keys(self) -> List[str]:
        """Return list of helpful context keys for web search."""
        return ['location_hint', 'entity_type', 'event_type', 'additional_keywords']
    
    async def execute(self, entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute web search for the given entity.
        
        Args:
            entity_name: Name of the entity to search for
            context: Additional context for constructing search queries
            
        Returns:
            Dictionary containing search results and metadata
            
        Raises:
            StrategyExecutionError: If the search fails
        """
        try:
            self._search_stats['total_searches'] += 1
            
            # First, do primary search
            primary_results = await self._do_primary_search(entity_name, context)
            
            # For artists, also try a targeted social media search
            entity_type = context.get('entity_type', '')
            if entity_type == 'artist':
                social_results = await self._do_social_media_search(entity_name, context)
                # Combine results, prioritizing primary results
                combined_results = primary_results.get('results', [])[:3]  # Take top 3 primary
                combined_results.extend(social_results.get('results', [])[:2])  # Add top 2 social
                
                return {
                    'success': True,
                    'results': combined_results,
                    'result_count': len(combined_results),
                    'search_metadata': {
                        'primary_count': len(primary_results.get('results', [])),
                        'social_count': len(social_results.get('results', [])),
                        'combined_count': len(combined_results)
                    }
                }
            else:
                return primary_results
                
        except Exception as e:
            self._search_stats['failed_searches'] += 1
            logger.error(f"Search failed for '{entity_name}': {e}")
            raise StrategyExecutionError(f"Web search failed: {e}")
    
    async def _do_primary_search(self, entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the primary search for the entity."""
        try:
            self._search_stats['total_searches'] += 1
            
            # Construct intelligent search query
            search_query = self._construct_search_query(entity_name, context)
            
            # Perform the search
            search_results = await self._perform_search(search_query)
            
            # Process and validate results
            processed_results = self._process_search_results(search_results, entity_name, context)
            
            self._search_stats['successful_searches'] += 1
            
            return {
                'strategy': self.strategy_name,
                'entity_name': entity_name,
                'search_query': search_query,
                'results': processed_results,
                'result_count': len(processed_results),
                'metadata': {
                    'search_timestamp': asyncio.get_event_loop().time(),
                    'context_used': context,
                    'max_results': self.max_results
                }
            }
            
        except Exception as e:
            self._search_stats['failed_searches'] += 1
            logger.error(f"Web search failed for entity '{entity_name}': {e}")
            raise StrategyExecutionError(self.strategy_name, entity_name, e)
    
    def _construct_search_query(self, entity_name: str, context: Dict[str, Any]) -> str:
        """
        Construct an intelligent search query based on entity and context.
        
        Args:
            entity_name: Name of the entity
            context: Context information
            
        Returns:
            Optimized search query string
        """
        entity_type = context.get('entity_type', '').lower()
        location_hint = context.get('location_hint', '')
        
        # Create entity-specific queries that are more likely to find relevant information
        if entity_type == 'venue':
            # For venues, prioritize location-based searches
            if location_hint:
                query = f'"{entity_name}" venue {location_hint} address location'
            else:
                query = f'"{entity_name}" venue location address events concerts'
                
        elif entity_type == 'artist':
            # Simple, focused query for artists - Tavily works better with concise queries
            query = f'"{entity_name}" music'
                
        elif entity_type == 'instructor':
            query = f'"{entity_name}" instructor teacher professor biography credentials'
            
        elif entity_type == 'organization':
            query = f'"{entity_name}" organization company about contact'
            
        elif entity_type == 'speaker':
            query = f'"{entity_name}" speaker biography expertise credentials'
            
        else:
            # Generic fallback
            query = f'"{entity_name}" biography information about'
        
        # Add event context if available
        event_type = context.get('event_type', '')
        if event_type and event_type.lower() in ['music', 'concert', 'festival']:
            if entity_type == 'artist':
                query += f' {event_type} live concert'
        
        # Ensure we don't exceed reasonable length
        if len(query) > 200:
            query = query[:197] + '...'
        
        return query
    
    async def _perform_search(self, search_query: str) -> List[Dict[str, Any]]:
        """
        Perform the actual web search using Tavily API.
        
        Args:
            search_query: The search query to execute
            
        Returns:
            List of search results
        """
        if not self.api_key:
            logger.warning("No Tavily API key configured, using mock search results")
            return self._generate_mock_search_results(search_query)
        
        try:
            # Use actual Tavily client
            async with TavilyClient(api_key=self.api_key) as tavily_client:
                results = await tavily_client._search(
                    query=search_query, 
                    max_results=self.max_results,
                    search_depth='basic'
                )
                
                # Convert TavilySearchResult objects to dictionaries
                return [result.raw_data for result in results]
            
        except Exception as e:
            logger.error(f"Tavily API call failed for query '{search_query}': {e}")
            # Return mock results as fallback
            return self._generate_mock_search_results(search_query)
    
    def _generate_mock_search_results(self, search_query: str) -> List[Dict[str, Any]]:
        """
        Generate mock search results for testing and development.
        
        Args:
            search_query: The search query
            
        Returns:
            List of mock search results
        """
        # Extract entity name from query (first word/phrase)
        entity_name = search_query.split()[0] if search_query else "Unknown"
        
        # Generate consistent but varied mock results
        query_hash = abs(hash(search_query))
        
        mock_results = []
        
        # Official website result
        mock_results.append({
            'title': f'{entity_name} - Official Website',
            'url': f'https://{entity_name.lower().replace(" ", "")}.com',
            'content': f'Official website of {entity_name}. Find the latest information, '
                      f'news, and updates about {entity_name}. Contact information and '
                      f'official announcements are available here.',
            'score': 0.95,
            'published_date': '2024-01-15'
        })
        
        # Wikipedia-style result
        mock_results.append({
            'title': f'{entity_name} - Wikipedia',
            'url': f'https://en.wikipedia.org/wiki/{entity_name.replace(" ", "_")}',
            'content': f'{entity_name} is a notable entity with significant background. '
                      f'This comprehensive article covers the history, achievements, '
                      f'and important details about {entity_name}.',
            'score': 0.88,
            'published_date': '2024-02-01'
        })
        
        # News/article result
        mock_results.append({
            'title': f'Latest News About {entity_name}',
            'url': f'https://news.example.com/article/{query_hash % 10000}',
            'content': f'Recent developments and news coverage of {entity_name}. '
                      f'This article provides current information and recent updates '
                      f'about {entity_name} and related activities.',
            'score': 0.75,
            'published_date': '2024-03-10'
        })
        
        # Social media result
        if 'artist' in search_query.lower() or 'musician' in search_query.lower():
            mock_results.append({
                'title': f'{entity_name} on Instagram',
                'url': f'https://instagram.com/{entity_name.lower().replace(" ", "")}',
                'content': f'Official Instagram account of {entity_name}. '
                          f'Follow for latest photos, updates, and behind-the-scenes content.',
                'score': 0.82,
                'published_date': '2024-03-15'
            })
        
        # Directory/listing result
        if 'venue' in search_query.lower() or 'location' in search_query.lower():
            mock_results.append({
                'title': f'{entity_name} - Venue Information',
                'url': f'https://venues.example.com/{entity_name.replace(" ", "-").lower()}',
                'content': f'Complete venue information for {entity_name}. '
                          f'Address, capacity, facilities, and booking information. '
                          f'Located in the heart of the city with excellent accessibility.',
                'score': 0.79,
                'published_date': '2024-02-20'
            })
        
        return mock_results[:self.max_results]
    
    def _process_search_results(self, search_results: List[Dict[str, Any]], 
                              entity_name: str, context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Process and clean up search results.
        
        Args:
            search_results: Raw search results
            entity_name: Name of the entity being searched
            context: Search context
            
        Returns:
            Processed and cleaned search results
        """
        processed_results = []
        
        for result in search_results:
            # Clean and validate result
            processed_result = {
                'title': result.get('title', '').strip(),
                'url': result.get('url', '').strip(),
                'content': result.get('content', '').strip(),
                'score': result.get('score', 0.0),
                'published_date': result.get('published_date', ''),
                'relevance_indicators': self._extract_relevance_indicators(result, entity_name)
            }
            
            # Skip results with missing essential data
            if not processed_result['title'] or not processed_result['url']:
                continue
            
            # Truncate long content
            if len(processed_result['content']) > 500:
                processed_result['content'] = processed_result['content'][:497] + '...'
            
            processed_results.append(processed_result)
        
        # Sort by score (highest first)
        processed_results.sort(key=lambda x: x['score'], reverse=True)
        
        return processed_results
    
    def _extract_relevance_indicators(self, result: Dict[str, Any], entity_name: str) -> List[str]:
        """
        Extract indicators of relevance from a search result.
        
        Args:
            result: Search result dictionary
            entity_name: Name of the entity
            
        Returns:
            List of relevance indicators
        """
        indicators = []
        
        title = result.get('title', '').lower()
        url = result.get('url', '').lower()
        content = result.get('content', '').lower()
        
        entity_lower = entity_name.lower()
        
        # Check for official indicators
        if 'official' in title or entity_lower.replace(' ', '') in url:
            indicators.append('official')
        
        # Check for social media
        social_platforms = ['instagram', 'twitter', 'facebook', 'linkedin', 'youtube']
        for platform in social_platforms:
            if platform in url:
                indicators.append(f'social_{platform}')
        
        # Check for content type indicators
        if 'wikipedia' in url:
            indicators.append('encyclopedia')
        elif 'news' in url or 'article' in title:
            indicators.append('news')
        elif 'bio' in title or 'biography' in content:
            indicators.append('biography')
        
        return indicators
    
    def get_search_stats(self) -> Dict[str, Any]:
        """
        Get search statistics for monitoring and optimization.
        
        Returns:
            Dictionary containing search statistics
        """
        total_searches = self._search_stats['total_searches']
        
        return {
            'search_stats': self._search_stats.copy(),
            'success_rate': (
                self._search_stats['successful_searches'] / max(1, total_searches)
            ),
            'failure_rate': (
                self._search_stats['failed_searches'] / max(1, total_searches)
            )
        }
    
    def reset_stats(self) -> None:
        """Reset search statistics."""
        self._search_stats = {
            'total_searches': 0,
            'successful_searches': 0,
            'failed_searches': 0,
            'cache_hits': 0
        }
    
    async def _do_social_media_search(self, entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a targeted social media search for artists."""
        try:
            # Simple, focused social media query
            social_query = f'"{entity_name}" instagram twitter facebook'
            
            # Perform the search
            search_results = await self._perform_search(social_query)
            
            # Process results
            processed_results = self._process_search_results(search_results, entity_name, context)
            
            return {
                'results': processed_results,
                'result_count': len(processed_results),
                'search_query': social_query
            }
            
        except Exception as e:
            logger.error(f"Social media search failed for '{entity_name}': {e}")
            return {'results': [], 'result_count': 0, 'search_query': ''}
