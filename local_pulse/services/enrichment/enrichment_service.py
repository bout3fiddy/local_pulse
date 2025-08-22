"""
Enhanced enrichment service with improved query strategies and robust JSON parsing.

This addresses the false negatives by:
1. Using multiple query strategies including Dutch terms
2. Robust JSON parsing that handles LLM explanations
3. Better search patterns for Dutch artists
4. Fallback mechanisms for failed enrichments
"""

import json
import logging
import re
from typing import Optional, List, Dict, Any
from tavily import TavilyClient
import httpx

from ...data.schemas import (
    CachedVenue, CachedArtist, EnrichmentStatus, EventData, EnrichmentResult
)
from ...app.core.config import settings
from .cache_service import get_cache_service
from .query_generator import AIQueryGenerator

logger = logging.getLogger(__name__)


class EnhancedEnrichmentService:
    """Enhanced enrichment service with improved search and parsing."""
    
    def __init__(self, tavily_client: Optional[TavilyClient] = None, http_client: Optional[httpx.AsyncClient] = None):
        """Initialize the enhanced enrichment service."""
        self.tavily_client = tavily_client or TavilyClient(api_key=settings.TAVILY_API_KEY)
        self.http_client = http_client or httpx.AsyncClient()
        self.cache_service = get_cache_service()
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
        self.query_generator = AIQueryGenerator(self.http_client)
    
    async def _generate_artist_queries(self, artist_name: str, context: Optional[Dict[str, Any]] = None) -> List[str]:
        """Generate AI-powered query strategies for artist search."""
        return await self.query_generator.generate_artist_queries(artist_name, context)
    
    async def _generate_venue_queries(self, venue_name: str, city: str, context: Optional[Dict[str, Any]] = None) -> List[str]:
        """Generate AI-powered query strategies for venue search."""
        return await self.query_generator.generate_venue_queries(venue_name, city, context)
    
    def _extract_json_from_response(self, response: str) -> Optional[Dict[str, Any]]:
        """Extract JSON from LLM response, handling extra text gracefully."""
        try:
            # First, try direct parsing
            return json.loads(response.strip())
        except json.JSONDecodeError:
            pass
        
        # Try to extract JSON from response with extra text
        try:
            # Look for JSON pattern in the response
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
            # Find the first { and try to parse from there
            start = response.find('{')
            if start != -1:
                # Find the matching closing brace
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
        """Search with multiple queries and combine results, with early termination for efficiency."""
        all_results = []
        seen_urls = set()
        official_results_found = 0
        
        # Limit to first 3 queries to reduce API calls
        limited_queries = queries[:3]
        logger.info(f"Using {len(limited_queries)}/{len(queries)} queries to reduce API calls")
        
        for i, query in enumerate(limited_queries):
            try:
                logger.info(f"Trying query {i+1}/{len(limited_queries)}: {query}")
                results = self.tavily_client.search(query=query, max_results=max_results_per_query)
                
                if results.get('results'):
                    query_results = []
                    for result in results['results']:
                        url = result.get('url', '')
                        if url not in seen_urls:
                            seen_urls.add(url)
                            query_results.append(result)
                            
                            # Check for official-looking domains (prioritize social media)
                            url_lower = url.lower()
                            if any(domain in url_lower for domain in ['tiktok.com', 'youtube.com', 'spotify.com', 'instagram.com', 'bandcamp.com', 'soundcloud.com', '.nl']):
                                official_results_found += 1
                    
                    all_results.extend(query_results)
                    logger.info(f"Query returned {len(query_results)} new results (total: {len(all_results)})")
                    
                    # Early termination: if we have good results, stop making more API calls
                    if len(all_results) >= 6 and official_results_found >= 2:
                        logger.info(f"Early termination: found {len(all_results)} results with {official_results_found} official sources")
                        break
                        
            except Exception as e:
                logger.warning(f"Query failed: {query} - {e}")
                continue
        
        # Sort results to prioritize official sources (TikTok, YouTube, Spotify, Instagram first)
        def sort_key(result):
            url = result.get('url', '').lower()
            if 'tiktok.com' in url:
                return 0  # TikTok - highest priority
            elif 'youtube.com' in url:
                return 1  # YouTube - second priority
            elif 'spotify.com' in url:
                return 2  # Spotify - third priority
            elif 'instagram.com' in url:
                return 3  # Instagram - fourth priority
            elif any(domain in url for domain in ['bandcamp.com', 'soundcloud.com']):
                return 4  # Other music platforms - medium priority
            elif '.nl' in url or 'official' in url.lower():
                return 5  # Official/local - lower priority  
            else:
                return 6  # Other results - lowest priority
        
        all_results.sort(key=sort_key)
        
        return {"results": all_results[:10]}  # Limit to top 10 results
    
    async def enrich_artist(self, artist_name: str) -> CachedArtist:
        """Enhanced artist enrichment with multiple query strategies."""
        # Check cache first
        cached_artist = await self.cache_service.get_cached_artist(artist_name)
        if cached_artist and cached_artist.enrichment_status != EnrichmentStatus.PENDING:
            logger.info(f"Using cached artist data for {artist_name}")
            return cached_artist
        
        logger.info(f"Starting enhanced artist enrichment for {artist_name}")
        
        # Create initial artist record
        artist = CachedArtist(
            name=artist_name,
            enrichment_status=EnrichmentStatus.PENDING
        )
        
        try:
            # Generate AI-powered queries with context
            context = {
                "location": "Netherlands",  # Assume Netherlands based on project context
            }
            queries = await self._generate_artist_queries(artist_name, context)
            
            # Search with multiple strategies
            search_results = await self._search_with_multiple_queries(queries)
            
            # Handle no-signal case
            if not search_results.get('results') or len(search_results['results']) == 0:
                logger.info(f"No search results found for artist {artist_name}")
                artist.enrichment_status = EnrichmentStatus.NOT_FOUND
                await self.cache_service.cache_artist(artist)
                return artist
            
            logger.info(f"Found {len(search_results['results'])} total results for {artist_name}")
            
            # Enhanced synthesis with better prompt
            synthesized_data = await self._synthesize_artist_data_enhanced(artist_name, search_results)
            
            if synthesized_data:
                artist.genres = synthesized_data.get('genres')
                # Handle social_link properly to avoid HttpUrl warnings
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
            await self.cache_service.cache_artist(artist)
            return artist
            
        except Exception as e:
            logger.error(f"Error enriching artist {artist_name}: {str(e)}")
            artist.enrichment_status = EnrichmentStatus.NOT_FOUND
            await self.cache_service.cache_artist(artist)
            return artist
    
    async def enrich_venue(self, venue_name: str, city: str) -> CachedVenue:
        """Enhanced venue enrichment with multiple query strategies."""
        # Check cache first
        cached_venue = await self.cache_service.get_cached_venue(venue_name, city)
        if cached_venue and cached_venue.enrichment_status != EnrichmentStatus.PENDING:
            logger.info(f"Using cached venue data for {venue_name} in {city}")
            return cached_venue
        
        logger.info(f"Starting enhanced venue enrichment for {venue_name} in {city}")
        
        # Create initial venue record
        venue = CachedVenue(
            name=venue_name,
            city=city,
            enrichment_status=EnrichmentStatus.PENDING
        )
        
        try:
            # Generate AI-powered queries with context
            context = {
                "event_type": "music event",
            }
            queries = await self._generate_venue_queries(venue_name, city, context)
            
            # Search with multiple strategies
            search_results = await self._search_with_multiple_queries(queries)
            
            # Handle no-signal case
            if not search_results.get('results') or len(search_results['results']) == 0:
                logger.info(f"No search results found for venue {venue_name} in {city}")
                venue.enrichment_status = EnrichmentStatus.NOT_FOUND
                await self.cache_service.cache_venue(venue)
                return venue
            
            logger.info(f"Found {len(search_results['results'])} total results for {venue_name}")
            
            # Enhanced synthesis
            synthesized_data = await self._synthesize_venue_data_enhanced(venue_name, city, search_results)
            
            if synthesized_data:
                venue.address = synthesized_data.get('address')
                # Handle googleMapsUrl properly to avoid HttpUrl warnings
                google_maps_url = synthesized_data.get('googleMapsUrl')
                if google_maps_url and isinstance(google_maps_url, str) and google_maps_url.strip():
                    venue.googleMapsUrl = google_maps_url.strip()
                else:
                    venue.googleMapsUrl = None
                venue.enrichment_status = EnrichmentStatus.SUCCESS
                logger.info(f"Successfully enriched venue {venue_name} in {city}")
            else:
                venue.enrichment_status = EnrichmentStatus.NOT_FOUND
                logger.info(f"Low-signal data for venue {venue_name} in {city}")
            
            # Cache the result
            await self.cache_service.cache_venue(venue)
            return venue
            
        except Exception as e:
            logger.error(f"Error enriching venue {venue_name} in {city}: {str(e)}")
            venue.enrichment_status = EnrichmentStatus.NOT_FOUND
            await self.cache_service.cache_venue(venue)
            return venue
    
    async def _synthesize_artist_data_enhanced(self, artist_name: str, search_results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Enhanced artist data synthesis with robust JSON parsing."""
        synthesis_prompt = f"""You are a data extraction AI. Analyze the provided search results to find social media links and genres.

**CRITICAL INSTRUCTIONS:**

1. AGGRESSIVELY SEARCH for social media links in the content - look in URLs, text content, and any mentions
2. PRIORITIZE these platforms (in order): TikTok, YouTube, Spotify, Instagram, Bandcamp
3. Extract ANY social link you find, even if confidence is medium
4. For genres: extract any music genres mentioned
5. Respond with ONLY the JSON object, no additional text or explanations
6. If you find multiple social links, choose the BEST one from this priority list: TikTok > YouTube > Spotify > Instagram > Bandcamp > Other

**What to look for:**
- URLs containing: tiktok.com, youtube.com, spotify.com, instagram.com, bandcamp.com
- Social media handles like @username
- Profile links or mentions of these platforms
- Any reference to the artist's social presence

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
                # Use enhanced JSON extraction
                data = self._extract_json_from_response(response)
                
                if data and (data.get('genres') or data.get('social_link')):
                    logger.info(f"Successfully synthesized data for {artist_name}: {data}")
                    return data
                else:
                    logger.info(f"LLM returned null data for artist {artist_name}")
                    return None
            return None
            
        except Exception as e:
            logger.error(f"Error synthesizing artist data for {artist_name}: {str(e)}")
            return None
    
    async def _synthesize_venue_data_enhanced(self, venue_name: str, city: str, search_results: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Enhanced venue data synthesis with robust JSON parsing."""
        synthesis_prompt = f"""You are a data extraction AI. Analyze the provided search results to create a structured JSON object.

**CRITICAL RULES:**

1. Only extract information that you can verify with high confidence from the text.
2. If the results are ambiguous or could refer to multiple different entities, DO NOT GUESS. Return null for the fields.
3. If the content does not contain the requested information, return null.
4. Respond with ONLY the JSON object, no additional text or explanations.

**Original Query:**
"For the venue '{venue_name}' in {city}, find their address and Google Maps URL."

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
                # Use enhanced JSON extraction
                data = self._extract_json_from_response(response)
                
                if data and (data.get('address') or data.get('googleMapsUrl')):
                    logger.info(f"Successfully synthesized data for {venue_name}: {data}")
                    return data
                else:
                    logger.info(f"LLM returned null data for venue {venue_name}")
                    return None
            return None
            
        except Exception as e:
            logger.error(f"Error synthesizing venue data for {venue_name}: {str(e)}")
            return None
    
    async def _call_openrouter_api(self, prompt: str) -> Optional[str]:
        """Call OpenRouter API for LLM synthesis."""
        try:
            headers = {
                "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": "anthropic/claude-3.5-sonnet",
                "messages": [
                    {"role": "user", "content": prompt}
                ],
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
                logger.error(f"OpenRouter API error: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Error calling OpenRouter API: {str(e)}")
            return None
    
    async def _enrich_artist_with_queries(self, artist_name: str, queries: List[str]) -> CachedArtist:
        """Enrich artist using pre-generated queries."""
        # Check cache first
        cached_artist = await self.cache_service.get_cached_artist(artist_name)
        if cached_artist and cached_artist.enrichment_status != EnrichmentStatus.PENDING:
            logger.info(f"Using cached artist data for {artist_name}")
            return cached_artist
        
        logger.info(f"Enriching artist {artist_name} with {len(queries)} pre-generated queries")
        
        # Create initial artist record
        artist = CachedArtist(
            name=artist_name,
            enrichment_status=EnrichmentStatus.PENDING
        )
        
        try:
            # Search with pre-generated queries
            search_results = await self._search_with_multiple_queries(queries)
            
            # Handle no-signal case
            if not search_results.get('results') or len(search_results['results']) == 0:
                logger.info(f"No search results found for artist {artist_name}")
                artist.enrichment_status = EnrichmentStatus.NOT_FOUND
                await self.cache_service.cache_artist(artist)
                return artist
            
            logger.info(f"Found {len(search_results['results'])} total results for {artist_name}")
            
            # Enhanced synthesis
            synthesized_data = await self._synthesize_artist_data_enhanced(artist_name, search_results)
            
            if synthesized_data:
                artist.genres = synthesized_data.get('genres')
                # Handle social_link properly to avoid HttpUrl warnings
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
            await self.cache_service.cache_artist(artist)
            return artist
            
        except Exception as e:
            logger.error(f"Error enriching artist {artist_name}: {str(e)}")
            artist.enrichment_status = EnrichmentStatus.NOT_FOUND
            await self.cache_service.cache_artist(artist)
            return artist
    
    async def _enrich_venue_with_queries(self, venue_name: str, city: str, queries: List[str]) -> CachedVenue:
        """Enrich venue using pre-generated queries."""
        # Check cache first
        cached_venue = await self.cache_service.get_cached_venue(venue_name, city)
        if cached_venue and cached_venue.enrichment_status != EnrichmentStatus.PENDING:
            logger.info(f"Using cached venue data for {venue_name} in {city}")
            return cached_venue
        
        logger.info(f"Enriching venue {venue_name} with {len(queries)} pre-generated queries")
        
        # Create initial venue record
        venue = CachedVenue(
            name=venue_name,
            city=city,
            enrichment_status=EnrichmentStatus.PENDING
        )
        
        try:
            # Search with pre-generated queries
            search_results = await self._search_with_multiple_queries(queries)
            
            # Handle no-signal case
            if not search_results.get('results') or len(search_results['results']) == 0:
                logger.info(f"No search results found for venue {venue_name} in {city}")
                venue.enrichment_status = EnrichmentStatus.NOT_FOUND
                await self.cache_service.cache_venue(venue)
                return venue
            
            logger.info(f"Found {len(search_results['results'])} total results for {venue_name}")
            
            # Enhanced synthesis
            synthesized_data = await self._synthesize_venue_data_enhanced(venue_name, city, search_results)
            
            if synthesized_data:
                venue.address = synthesized_data.get('address')
                # Handle googleMapsUrl properly to avoid HttpUrl warnings
                google_maps_url = synthesized_data.get('googleMapsUrl')
                if google_maps_url and isinstance(google_maps_url, str) and google_maps_url.strip():
                    venue.googleMapsUrl = google_maps_url.strip()
                else:
                    venue.googleMapsUrl = None
                venue.enrichment_status = EnrichmentStatus.SUCCESS
                logger.info(f"Successfully enriched venue {venue_name} in {city}")
            else:
                venue.enrichment_status = EnrichmentStatus.NOT_FOUND
                logger.info(f"Low-signal data for venue {venue_name} in {city}")
            
            # Cache the result
            await self.cache_service.cache_venue(venue)
            return venue
            
        except Exception as e:
            logger.error(f"Error enriching venue {venue_name} in {city}: {str(e)}")
            venue.enrichment_status = EnrichmentStatus.NOT_FOUND
            await self.cache_service.cache_venue(venue)
            return venue
    
    async def close(self):
        """Close HTTP client connections."""
        await self.query_generator.close()
        await self.http_client.aclose()


async def run_enhanced_enrichment_pipeline(event_data: EventData, event_doc_id: str) -> EnrichmentResult:
    """Run the enhanced enrichment pipeline for an event with single API call for query generation."""
    enrichment_service = EnhancedEnrichmentService()
    
    try:
        logger.info(f"Starting enhanced enrichment pipeline for event {event_doc_id}")
        
        # Generate ALL queries in one API call
        event_info = {
            "event_name": event_data.eventName or "",
            "artists": [name.strip() for name in event_data.artists if name.strip()],
            "venue_name": event_data.venue.name or "",
            "venue_city": event_data.venue.locationDetails or ""
        }
        
        logger.info(f"Generating all queries in single API call for: {len(event_info['artists'])} artists + venue")
        all_queries = await enrichment_service.query_generator.generate_all_queries(event_info)
        
        # Enrich venue if available
        enriched_venue = None
        if event_data.venue.name and event_data.venue.locationDetails:
            venue_queries = all_queries.get('venue', [])
            if venue_queries:
                enriched_venue = await enrichment_service._enrich_venue_with_queries(
                    event_data.venue.name, 
                    event_data.venue.locationDetails,
                    venue_queries
                )
        
        # Enrich artists
        enriched_artists = []
        for artist_name in event_data.artists:
            if artist_name.strip():
                artist_queries = all_queries.get(artist_name.strip(), [])
                if artist_queries:
                    enriched_artist = await enrichment_service._enrich_artist_with_queries(
                        artist_name.strip(),
                        artist_queries
                    )
                    enriched_artists.append(enriched_artist)
        
        logger.info(f"Completed enhanced enrichment pipeline for event {event_doc_id}")
        
        return EnrichmentResult(
            event_id=event_doc_id,
            enriched_venue=enriched_venue,
            enriched_artists=enriched_artists,
            success=True
        )
        
    except Exception as e:
        logger.error(f"Error in enhanced enrichment pipeline for event {event_doc_id}: {str(e)}")
        return EnrichmentResult(
            event_id=event_doc_id,
            success=False,
            error_message=str(e)
        )
    
    finally:
        await enrichment_service.close()
