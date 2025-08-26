"""
Tavily search provider implementation.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List

from .base_provider import BaseSearchProvider
from de_onderbuik.clients.api.tavily_api import TavilyClient
# Note: Cost tracking is handled automatically by TavilyClient

logger = get_logger(__name__)


class TavilySearchProvider(BaseSearchProvider):
    """
    Tavily search provider that converts results to standardized format.
    
    Since Tavily doesn't naturally return structured data like SerpApi,
    this provider extracts structured information from snippets.
    """

    def __init__(self, api_key: str, max_results: int = 10):
        """
        Initialize Tavily provider.
        
        Args:
            api_key: Tavily API key
            max_results: Maximum number of results
        """
        self.api_key = api_key
        self.max_results = max_results

    def get_provider_name(self) -> str:
        """Return provider name."""
        return "tavily"

    async def search(self, query: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute Tavily search and convert to standardized format.
        
        Args:
            query: Search query
            context: Search context
            
        Returns:
            Standardized results dictionary
        """
        try:
            # Use existing TavilyClient
            async with TavilyClient(self.api_key) as client:
                tavily_results = await client._search(
                    query=query,
                    max_results=self.max_results,
                    search_depth='basic'
                )

                # Convert to standardized format
                return self._convert_tavily_results(tavily_results, context)

        except Exception as e:
            logger.error(f"Tavily search error: {e}")
            return self._empty_results()

    def _convert_tavily_results(self, tavily_results: List, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert Tavily results to standardized format.
        
        Formats Tavily's search results into the standardized search_results list.
        """
        search_results = []
        
        # Process each Tavily result
        for tavily_result in tavily_results:
            raw_data = tavily_result.raw_data
            search_results.append({
                'title': raw_data.get('title', ''),
                'url': raw_data.get('url', ''),
                'content': raw_data.get('content', ''),
                'snippet': raw_data.get('content', ''),  # Tavily uses 'content' field
                'source': 'tavily'
            })

        results = {
            'search_results': search_results,
            'search_metadata': {
                'original_provider': 'tavily',
                'results_processed': len(search_results)
            }
        }

        return self._add_timestamp(results)

    def _empty_results(self) -> Dict[str, Any]:
        """Return empty results structure."""
        results = {
            'search_results': [],
            'search_metadata': {}
        }

        return self._add_timestamp(results)