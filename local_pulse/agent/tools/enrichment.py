"""
Event enrichment tools for the Local Pulse agent.

This module combines web research and AI synthesis to enrich event data with
venue addresses, artist genres, and social media information. Uses caching
to minimize API costs.
"""

import json
import logging
import re
import asyncio
from typing import Optional, List, Dict, Any
from tavily import TavilyClient
import httpx
from langchain_core.tools import tool
from langchain_core.pydantic_v1 import BaseModel, Field

from ...data.schemas import (
    CachedVenue, CachedArtist, EnrichmentStatus, EventData, EnrichmentResult
)
from ...app.core.config import settings
from .cache import get_cache_manager

logger = logging.getLogger(__name__)


class EnrichmentInput(BaseModel):
    """Input schema for enrichment tool."""
    event_data: Dict[str, Any] = Field(description="Event data to enrich (with eventName, venue, artists)")
    event_id: str = Field(description="Unique identifier for the event")


class AIQueryGenerator:
    """AI-powered query generator for optimal search strategies."""
    
    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        """Initialize the query generator."""
        self.http_client = http_client or httpx.AsyncClient(timeout=30.0)
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
    
    async def generate_all_queries(self, event_data: Dict[str, Any]) -> Dict[str, List[str]]:
        """Generate all search queries for an entire event in one API call."""
        event_name = event_data.get('event_name', '')
        artists = event_data.get('artists', [])
        venue_name = event_data.get('venue_name', '')
        venue_city = event_data.get('venue_city', '')
        
        # Build comprehensive prompt for all entities at once
        prompt = f"""You are a multilingual search query optimization expert with deep knowledge of global music scenes.

**EVENT INFORMATION:**
- Event: "{event_name}"
- Artists: {', '.join([f'"{artist}"' for artist in artists])}
- Venue: "{venue_name}" in {venue_city}

**TASK:** Generate 3-4 optimized search queries for EACH entity to find:
- For VENUE: exact address and Google Maps URL
- For ARTISTS: music genres and official social media (Instagram, TikTok, YouTube, Spotify)

**LANGUAGE INTELLIGENCE:**
1. AUTO-DETECT language context from names and location
2. Use language(s) most likely to yield results (mix local + English)
3. Consider local music scenes and platforms

**REQUIRED JSON FORMAT (no explanations):**
{{
  "venue": ["query1", "query2", "query3", "query4", "query5"],
  "{artists[0] if artists else 'artist1'}": ["query1", "query2", "query3", "query4", "query5"]
}}"""

        try:
            response = await self._call_openrouter_api(prompt)
            if response:
                all_queries = json.loads(response.strip())
                if isinstance(all_queries, dict):
                    logger.info(f"Generated queries for {len(all_queries)} entities")
                    return all_queries
                    
            # Fallback to basic queries
            return self._fallback_all_queries(event_data)
                
        except Exception as e:
            logger.error(f"Error generating queries: {e}")
            return self._fallback_all_queries(event_data)
    
    def _fallback_all_queries(self, event_data: Dict[str, Any]) -> Dict[str, List[str]]:
        """Fallback queries if AI generation fails."""
        result = {}
        
        venue_name = event_data.get('venue_name', '')
        venue_city = event_data.get('venue_city', '')
        if venue_name:
            result['venue'] = [
                f"'{venue_name}' {venue_city} address location",
                f"site:google.com/maps '{venue_name}' {venue_city}",
                f"'{venue_name}' {venue_city} venue Netherlands"
            ]
        
        artists = event_data.get('artists', [])
        for artist in artists:
            if artist:
                result[artist] = [
                    f"site:instagram.com '{artist}' music",
                    f"site:youtube.com '{artist}' music",
                    f"site:tiktok.com '@{artist}' OR '{artist}'"
                ]
        
        return result
    
    async def _call_openrouter_api(self, prompt: str) -> Optional[str]:
        """Call OpenRouter API for query generation."""
        try:
            headers = {
                "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": "anthropic/claude-3.5-sonnet",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "max_tokens": 500
            }
            
            response = await self.http_client.post(
                f"{self.openrouter_base_url}/chat/completions",
                headers=headers,
                json=payload
            )
            
            if response.status_code == 200:
                result = response.json()
                return result["choices"][0]["message"]["content"].strip()
            else:
                logger.error(f"OpenRouter API error: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Error calling OpenRouter API: {str(e)}")
            return None
    
    async def close(self):
        """Close HTTP client connections."""
        await self.http_client.aclose()


class EnrichmentEngine:
    """Main enrichment engine combining search and synthesis."""
    
    def __init__(self):
        """Initialize the enrichment engine."""
        self.tavily_client = TavilyClient(api_key=settings.TAVILY_API_KEY)
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.cache_manager = get_cache_manager()
        self.query_generator = AIQueryGenerator(self.http_client)
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
    
    def _extract_json_from_response(self, response: str) -> Optional[Dict[str, Any]]:
        """Extract JSON from LLM response, handling extra text gracefully."""
        try:
            # First, try direct parsing
            return json.loads(response.strip())
        except json.JSONDecodeError:
            pass
        
        # Try to extract JSON from response with extra text
        try:
            json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
            matches = re.findall(json_pattern, response, re.DOTALL)
            
            for match in matches:
                try:
                    parsed = json.loads(match)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue
                    
        except Exception:
            pass
        
        # Try to extract just the first JSON object
        try:
            start = response.find('{')
            if start != -1:
                brace_count = 0
                end = start
                for i, char in enumerate(response[start:], start):
                    if char == '{':
                        brace_count += 1
                    elif char == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            end = i + 1
                            break
                
                json_str = response[start:end]
                return json.loads(json_str)
        except Exception:
            pass
        
        logger.error(f"Failed to extract JSON from response: {response[:200]}...")
        return None
    
    async def _search_with_multiple_queries(self, queries: List[str], max_results_per_query: int = 3) -> Dict[str, Any]:
        """Search with multiple queries and combine results."""
        all_results = []
        seen_urls = set()
        official_results_found = 0
        
        # Limit to first 3 queries to reduce API calls
        limited_queries = queries[:3]
        logger.info(f"Using {len(limited_queries)} queries for search")
        
        for i, query in enumerate(limited_queries):
            try:
                logger.info(f"Searching with query {i+1}: {query}")
                results = self.tavily_client.search(query=query, max_results=max_results_per_query)
                
                if results.get('results'):
                    query_results = []
                    for result in results['results']:
                        url = result.get('url', '')
                        if url not in seen_urls:
                            seen_urls.add(url)
                            query_results.append(result)
                            
                            # Check for official-looking domains
                            url_lower = url.lower()
                            if any(domain in url_lower for domain in ['tiktok.com', 'youtube.com', 'spotify.com', 'instagram.com', 'bandcamp.com', 'soundcloud.com', '.nl']):
                                official_results_found += 1
                    
                    all_results.extend(query_results)
                    logger.info(f"Query returned {len(query_results)} new results")
                    
                    # Early termination if we have good results
                    if len(all_results) >= 6 and official_results_found >= 2:
                        logger.info(f"Early termination: found sufficient results")
                        break
                        
            except Exception as e:
                logger.warning(f"Query failed: {query} - {e}")
                continue
        
        # Sort results to prioritize official sources
        def sort_key(result):
            url = result.get('url', '').lower()
            priority_order = [
                'tiktok.com', 'youtube.com', 'spotify.com', 'instagram.com',
                'bandcamp.com', 'soundcloud.com', '.nl', 'official'
            ]
            for i, domain in enumerate(priority_order):
                if domain in url:
                    return i
            return len(priority_order)
        
        all_results.sort(key=sort_key)
        return {"results": all_results[:10]}
    
    async def _synthesize_artist_data(self, artist_name: str, search_results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Synthesize artist data from search results using LLM."""
        synthesis_prompt = f"""You are a data extraction AI. Analyze the provided search results to find social media links and genres.

**CRITICAL INSTRUCTIONS:**
1. AGGRESSIVELY SEARCH for social media links - look in URLs, text content, and any mentions
2. PRIORITIZE platforms: TikTok > YouTube > Spotify > Instagram > Bandcamp
3. Extract ANY social link you find, even if confidence is medium
4. For genres: extract any music genres mentioned
5. Respond with ONLY the JSON object, no additional text

**Artist:** '{artist_name}'

**Search Results:**
{json.dumps(search_results, indent=2)}

**JSON Output (ONLY JSON, no explanations):**
{{
  "genres": ["string"] or null,
  "social_link": "string or null"
}}"""

        try:
            response = await self._call_openrouter_api(synthesis_prompt)
            if response:
                data = self._extract_json_from_response(response)
                if data and (data.get('genres') or data.get('social_link')):
                    logger.info(f"Successfully synthesized data for {artist_name}")
                    return data
            return None
            
        except Exception as e:
            logger.error(f"Error synthesizing artist data: {str(e)}")
            return None
    
    async def _synthesize_venue_data(self, venue_name: str, city: str, search_results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Synthesize venue data from search results using LLM."""
        synthesis_prompt = f"""You are a data extraction AI. Analyze the provided search results to create a structured JSON object.

**CRITICAL RULES:**
1. Only extract information that you can verify with high confidence from the text
2. If the results are ambiguous or could refer to multiple different entities, return null
3. Respond with ONLY the JSON object, no additional text

**Venue:** '{venue_name}' in {city}

**Search Results:**
{json.dumps(search_results, indent=2)}

**JSON Output (ONLY JSON, no explanations):**
{{
  "address": "string or null",
  "googleMapsUrl": "string or null"
}}"""

        try:
            response = await self._call_openrouter_api(synthesis_prompt)
            if response:
                data = self._extract_json_from_response(response)
                if data and (data.get('address') or data.get('googleMapsUrl')):
                    logger.info(f"Successfully synthesized data for {venue_name}")
                    return data
            return None
            
        except Exception as e:
            logger.error(f"Error synthesizing venue data: {str(e)}")
            return None
    
    async def _call_openrouter_api(self, prompt: str) -> Optional[str]:
        """Call OpenRouter API for synthesis."""
        try:
            headers = {
                "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": "anthropic/claude-3.5-sonnet",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": 1000
            }
            
            response = await self.http_client.post(
                f"{self.openrouter_base_url}/chat/completions",
                headers=headers,
                json=payload
            )
            
            if response.status_code == 200:
                result = response.json()
                return result["choices"][0]["message"]["content"].strip()
            else:
                logger.error(f"OpenRouter API error: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Error calling OpenRouter API: {str(e)}")
            return None
    
    async def enrich_artist(self, artist_name: str, queries: List[str]) -> CachedArtist:
        """Enrich artist using pre-generated queries."""
        # Check cache first
        cached_artist = await self.cache_manager.get_cached_artist(artist_name)
        if cached_artist and cached_artist.enrichment_status != EnrichmentStatus.PENDING:
            logger.info(f"Using cached artist data for {artist_name}")
            return cached_artist
        
        logger.info(f"Enriching artist {artist_name}")
        
        # Create initial artist record
        artist = CachedArtist(
            name=artist_name,
            enrichment_status=EnrichmentStatus.PENDING
        )
        
        try:
            # Search with pre-generated queries
            search_results = await self._search_with_multiple_queries(queries)
            
            if not search_results.get('results'):
                logger.info(f"No search results found for artist {artist_name}")
                artist.enrichment_status = EnrichmentStatus.NOT_FOUND
                await self.cache_manager.cache_artist(artist)
                return artist
            
            # Synthesize data
            synthesized_data = await self._synthesize_artist_data(artist_name, search_results)
            
            if synthesized_data:
                artist.genres = synthesized_data.get('genres')
                social_link = synthesized_data.get('social_link')
                if social_link and isinstance(social_link, str) and social_link.strip():
                    artist.social_link = social_link.strip()
                else:
                    artist.social_link = None
                artist.enrichment_status = EnrichmentStatus.SUCCESS
                logger.info(f"Successfully enriched artist {artist_name}")
            else:
                artist.enrichment_status = EnrichmentStatus.NOT_FOUND
                logger.info(f"Low-signal data for artist {artist_name}")
            
            # Cache the result
            await self.cache_manager.cache_artist(artist)
            return artist
            
        except Exception as e:
            logger.error(f"Error enriching artist {artist_name}: {str(e)}")
            artist.enrichment_status = EnrichmentStatus.NOT_FOUND
            await self.cache_manager.cache_artist(artist)
            return artist
    
    async def enrich_venue(self, venue_name: str, city: str, queries: List[str]) -> CachedVenue:
        """Enrich venue using pre-generated queries."""
        # Check cache first
        cached_venue = await self.cache_manager.get_cached_venue(venue_name, city)
        if cached_venue and cached_venue.enrichment_status != EnrichmentStatus.PENDING:
            logger.info(f"Using cached venue data for {venue_name} in {city}")
            return cached_venue
        
        logger.info(f"Enriching venue {venue_name} in {city}")
        
        # Create initial venue record
        venue = CachedVenue(
            name=venue_name,
            city=city,
            enrichment_status=EnrichmentStatus.PENDING
        )
        
        try:
            # Search with pre-generated queries
            search_results = await self._search_with_multiple_queries(queries)
            
            if not search_results.get('results'):
                logger.info(f"No search results found for venue {venue_name}")
                venue.enrichment_status = EnrichmentStatus.NOT_FOUND
                await self.cache_manager.cache_venue(venue)
                return venue
            
            # Synthesize data
            synthesized_data = await self._synthesize_venue_data(venue_name, city, search_results)
            
            if synthesized_data:
                venue.address = synthesized_data.get('address')
                google_maps_url = synthesized_data.get('googleMapsUrl')
                if google_maps_url and isinstance(google_maps_url, str) and google_maps_url.strip():
                    venue.googleMapsUrl = google_maps_url.strip()
                else:
                    venue.googleMapsUrl = None
                venue.enrichment_status = EnrichmentStatus.SUCCESS
                logger.info(f"Successfully enriched venue {venue_name}")
            else:
                venue.enrichment_status = EnrichmentStatus.NOT_FOUND
                logger.info(f"Low-signal data for venue {venue_name}")
            
            # Cache the result
            await self.cache_manager.cache_venue(venue)
            return venue
            
        except Exception as e:
            logger.error(f"Error enriching venue {venue_name}: {str(e)}")
            venue.enrichment_status = EnrichmentStatus.NOT_FOUND
            await self.cache_manager.cache_venue(venue)
            return venue
    
    async def close(self):
        """Close connections."""
        await self.query_generator.close()
        await self.http_client.aclose()


# Global enrichment engine instance
_enrichment_engine: Optional[EnrichmentEngine] = None


def get_enrichment_engine() -> EnrichmentEngine:
    """Get or create the global enrichment engine instance."""
    global _enrichment_engine
    if _enrichment_engine is None:
        _enrichment_engine = EnrichmentEngine()
    return _enrichment_engine


@tool("enrich_event_data", args_schema=EnrichmentInput)
async def enrich_event_data_tool(event_data: Dict[str, Any], event_id: str) -> Dict[str, Any]:
    """LangChain tool wrapper for event enrichment."""
    return await _enrich_event_data_impl(event_data, event_id)


async def _enrich_event_data_impl(event_data: Dict[str, Any], event_id: str) -> Dict[str, Any]:
    """
    Enrich event data with venue and artist information from web sources.
    
    This tool enhances event information by:
    - Finding venue addresses and Google Maps URLs
    - Discovering artist genres and social media links
    - Using cached data when available to minimize API costs
    
    The enrichment process uses AI-powered query generation to create culturally-aware
    search strategies, then synthesizes results using LLM for accurate data extraction.
    
    Args:
        event_data: Dictionary containing event information with:
            - eventName: Name of the event
            - venue: Dictionary with name and locationDetails
            - artists: List of artist names
        event_id: Unique identifier for the event
        
    Returns:
        Dictionary containing enriched venue and artist data
    """
    try:
        logger.info(f"TOOL: Enriching event {event_id}")
        
        engine = get_enrichment_engine()
        
        # Prepare event info for query generation
        event_info = {
            "event_name": event_data.get("eventName", ""),
            "artists": [name.strip() for name in event_data.get("artists", []) if name.strip()],
            "venue_name": event_data.get("venue", {}).get("name", ""),
            "venue_city": event_data.get("venue", {}).get("locationDetails", "")
        }
        
        # Generate all queries in single API call
        logger.info(f"Generating queries for {len(event_info['artists'])} artists + venue")
        all_queries = await engine.query_generator.generate_all_queries(event_info)
        
        # Enrich venue if available
        enriched_venue = None
        if event_info["venue_name"] and event_info["venue_city"]:
            venue_queries = all_queries.get('venue', [])
            if venue_queries:
                enriched_venue = await engine.enrich_venue(
                    event_info["venue_name"], 
                    event_info["venue_city"],
                    venue_queries
                )
        
        # Enrich artists
        enriched_artists = []
        for artist_name in event_info["artists"]:
            artist_queries = all_queries.get(artist_name, [])
            if artist_queries:
                enriched_artist = await engine.enrich_artist(artist_name, artist_queries)
                enriched_artists.append(enriched_artist)
        
        logger.info(f"Completed enrichment for event {event_id}")
        
        return {
            "success": True,
            "event_id": event_id,
            "enriched_venue": enriched_venue.model_dump() if enriched_venue else None,
            "enriched_artists": [artist.model_dump() for artist in enriched_artists],
            "enrichment_stats": {
                "venues_enriched": 1 if enriched_venue and enriched_venue.enrichment_status == EnrichmentStatus.SUCCESS else 0,
                "artists_enriched": sum(1 for a in enriched_artists if a.enrichment_status == EnrichmentStatus.SUCCESS),
                "cache_hits": sum(1 for a in enriched_artists if a.enrichment_status != EnrichmentStatus.PENDING)
            }
        }
        
    except Exception as e:
        logger.error(f"Error in enrich_event_data_tool: {e}")
        return {
            "success": False,
            "event_id": event_id,
            "error": str(e),
            "enriched_venue": None,
            "enriched_artists": []
        }
