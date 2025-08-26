"""
SerpApi search provider implementation.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, Optional
import aiohttp

from .base_provider import BaseSearchProvider
from de_onderbuik.utils.cost_tracker import cost_tracker

logger = get_logger(__name__)


class SerpApiSearchProvider(BaseSearchProvider):
    """
    SerpApi search provider that returns standardized results.
    
    This provider naturally returns structured data in the format we need,
    including knowledge_graph, profiles, and organic_results.
    """

    def __init__(self, api_key: str, gl: str = "us", hl: str = "en", country: str = "netherlands"):
        """
        Initialize SerpApi provider.
        
        Args:
            api_key: SerpApi API key
            gl: Country code for search results
            hl: Language code for search results
            country: Country name for location-based searches
        """
        self.api_key = api_key
        self.gl = gl
        self.hl = hl
        self.country = country
        self.base_url = "https://serpapi.com/search"

    def get_provider_name(self) -> str:
        """Return provider name."""
        return "serpapi"

    async def search(self, query: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute SerpApi search and return standardized results.
        
        Args:
            query: Search query
            context: Search context
            
        Returns:
            Standardized results dictionary
        """
        # Check if API key is available
        if not self.api_key:
            logger.warning("SerpApi API key not available, returning empty results")
            return self._empty_results()
        
        try:
            # Build SerpApi parameters
            params = {
                'api_key': self.api_key,
                'q': query,
                'gl': self.gl,
                'hl': self.hl,
                'google_domain': 'google.com'
            }
            
            # Add location parameter for venue searches
            entity_type = context.get('entity_type', '')
            if entity_type == 'venue' and self.country:
                # Append country to venue queries for better location accuracy
                if self.country.lower() not in query.lower():
                    params['q'] = f"{query} {self.country}"

            # Make API call
            async with aiohttp.ClientSession() as session:
                async with session.get(self.base_url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # Track cost for successful search
                        cost_tracker.track_serpapi_search(
                            search_count=1,
                            metadata={
                                'query': params['q'],
                                'entity_type': context.get('entity_type', 'unknown'),
                                'response_status': response.status
                            }
                        )
                        
                        return self._process_serpapi_response(data)
                    else:
                        logger.error(f"SerpApi request failed: {response.status}")
                        
                        # Still track cost even for failed requests (SerpAPI charges for all requests)
                        cost_tracker.track_serpapi_search(
                            search_count=1,
                            metadata={
                                'query': params['q'],
                                'entity_type': context.get('entity_type', 'unknown'),
                                'response_status': response.status,
                                'failed': True
                            }
                        )
                        
                        return self._empty_results()

        except Exception as e:
            logger.error(f"SerpApi search error: {e}")
            return self._empty_results()

    def _process_serpapi_response(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process SerpApi response into standardized format.
        
        Extracts relevant information from knowledge_graph and organic_results
        and formats them into a standardized search_results list.
        """
        search_results = []
        
        # Extract knowledge graph information (priority content)
        kg = data.get('knowledge_graph')
        if kg:
            search_results.append({
                'title': kg.get('title', ''),
                'url': kg.get('website', ''),
                'content': self._format_knowledge_graph_content(kg),
                'snippet': kg.get('merchant_description', kg.get('description', '')),
                'source': 'knowledge_graph'
            })
        
        # Extract organic search results
        organic_results = data.get('organic_results', [])
        for result in organic_results:
            if result:
                search_results.append({
                    'title': result.get('title', ''),
                    'url': result.get('link', ''),
                    'content': result.get('snippet', ''),
                    'snippet': result.get('snippet', ''),
                    'source': 'organic'
                })
        
        results = {
            'search_results': search_results,
            'search_metadata': data.get('search_metadata', {})
        }

        return self._add_timestamp(results)
    
    def _format_knowledge_graph_content(self, kg: Dict[str, Any]) -> str:
        """
        Format knowledge graph information into readable content.
        
        Args:
            kg: Knowledge graph data from SerpAPI
            
        Returns:
            Formatted content string
        """
        content_parts = []
        
        if kg.get('title'):
            content_parts.append(f"Knowledge Graph: {kg['title']}")
        
        if kg.get('type'):
            content_parts.append(f"Type: {kg['type']}")
        
        if kg.get('address'):
            content_parts.append(f"Address: {kg['address']}")
        
        if kg.get('merchant_description'):
            content_parts.append(f"Description: {kg['merchant_description']}")
        
        if kg.get('rating') and kg.get('review_count'):
            content_parts.append(f"Rating: {kg['rating']} ({kg['review_count']} reviews)")
        
        if kg.get('raw_hours'):
            content_parts.append(f"Hours: {kg['raw_hours']}")
        
        if kg.get('website'):
            content_parts.append(f"Website: {kg['website']}")
        
        # Add social media profiles if available
        if kg.get('profiles'):
            social_links = [profile.get('link') for profile in kg['profiles'] if profile.get('link')]
            if social_links:
                content_parts.append(f"Social Media: {', '.join(social_links[:3])}")
        
        return '. '.join(content_parts) if content_parts else 'Limited information available'

    def _empty_results(self) -> Dict[str, Any]:
        """Return empty results structure."""
        results = {
            'search_results': [],
            'search_metadata': {}
        }

        return self._add_timestamp(results)