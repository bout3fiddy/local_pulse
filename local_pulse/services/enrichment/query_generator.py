"""
AI-powered query generation service.

This service uses LLM to intelligently generate optimal search queries
for finding information about artists and venues, rather than using hardcoded patterns.
"""

import json
import logging
from typing import List, Dict, Any, Optional
import httpx

from ...app.core.config import settings

logger = logging.getLogger(__name__)


class AIQueryGenerator:
    """AI-powered query generator using LLM to create optimal search strategies."""
    
    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        """Initialize the AI query generator."""
        self.http_client = http_client or httpx.AsyncClient()
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
    
    async def generate_all_queries(self, event_data: Dict[str, Any]) -> Dict[str, List[str]]:
        """
        Generate all search queries for an entire event in one API call.
        
        Args:
            event_data: Dictionary containing event information with artists, venue, etc.
            
        Returns:
            Dictionary with queries for each entity: {
                "venue": [...],
                "artist_NAME": [...],
                ...
            }
        """
        
        # Extract event information
        event_name = event_data.get('event_name', '')
        artists = event_data.get('artists', [])
        venue_name = event_data.get('venue_name', '')
        venue_city = event_data.get('venue_city', '')
        
        # Build comprehensive prompt for all entities at once
        prompt = f"""You are a multilingual search query optimization expert with deep knowledge of global music scenes and cultural contexts.

**EVENT INFORMATION:**
- Event: "{event_name}"
- Artists: {', '.join([f'"{artist}"' for artist in artists])}
- Venue: "{venue_name}" in {venue_city}

**TASK:** Generate 5-6 optimized search queries for EACH entity (venue + all artists) to find:
- For VENUE: exact address and Google Maps URL
- For ARTISTS: music genres and official social media (Instagram, Bandcamp, Spotify, website)

**LANGUAGE INTELLIGENCE INSTRUCTIONS:**
1. **AUTO-DETECT LANGUAGE CONTEXT:** Analyze the artist names, venue names, and city to determine the most likely cultural/linguistic context
2. **CHOOSE OPTIMAL LANGUAGES:** Use the language(s) most likely to yield results:
   - If names appear Dutch/German/Scandinavian → use local language terms + English
   - If names appear French/Spanish/Italian → use local language terms + English  
   - If names appear Japanese/Korean → use local terms + English
   - If unclear → use English + most probable local language
3. **CULTURAL AWARENESS:** Consider local music scenes, platforms, and terminology
4. **PLATFORM INTELLIGENCE:** Some platforms work better with certain languages

**SEARCH STRATEGIES:**
- Mix of English and detected local language terms
- Direct searches with quotes for exact matches
- Site-specific searches (site:instagram.com, site:bandcamp.com, etc.)
- Local music terminology and scene-specific terms
- Platform-specific searches optimized for that platform's user base
- Cultural context-aware terms (underground, independent, experimental, etc.)

**EXAMPLES OF LANGUAGE-AWARE QUERIES:**
- Dutch context: "ARTIST muziek Nederland genre", "VENUE adres locatie"
- German context: "ARTIST Musik Deutschland Genre", "VENUE Adresse Standort"
- French context: "ARTIST musique France genre", "VENUE adresse lieu"
- Japanese context: "ARTIST 音楽 ジャンル", "VENUE 住所 場所"
- Global: "ARTIST music genre official", "site:instagram.com ARTIST"

**REQUIRED JSON FORMAT:**
Return ONLY a JSON object with this exact structure (no explanations):

{{
  "venue": [
    "query1 for venue",
    "query2 for venue", 
    "query3 for venue",
    "query4 for venue",
    "query5 for venue"
  ],
  "{artists[0] if artists else 'unknown'}": [
    "query1 for artist1",
    "query2 for artist1",
    "query3 for artist1", 
    "query4 for artist1",
    "query5 for artist1"
  ]{"," if len(artists) > 1 else ""}
  {f'"{artists[1]}": [' if len(artists) > 1 else ""}{'"query1 for artist2",' if len(artists) > 1 else ""}{'"query2 for artist2",' if len(artists) > 1 else ""}{'"query3 for artist2",' if len(artists) > 1 else ""}{'"query4 for artist2",' if len(artists) > 1 else ""}{'"query5 for artist2"' if len(artists) > 1 else ""}{']' if len(artists) > 1 else ""}{"," if len(artists) > 2 else ""}
  {f'"{artists[2]}": [...]' if len(artists) > 2 else ""}
}}

**AUTO-DETECT AND GENERATE:** Analyze the names and context, choose the optimal language mix, and generate culturally-aware queries for: {venue_name} + {', '.join(artists)}"""

        try:
            response = await self._call_openrouter_api(prompt)
            if response:
                # Parse the JSON response
                all_queries = json.loads(response.strip())
                
                if isinstance(all_queries, dict):
                    logger.info(f"Generated queries for {len(all_queries)} entities in single API call")
                    return all_queries
                else:
                    logger.warning("Invalid query structure from AI - not a dictionary")
                    return self._fallback_all_queries(event_data)
            else:
                logger.warning("No response from AI query generator")
                return self._fallback_all_queries(event_data)
                
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI-generated queries: {e}")
            logger.error(f"Response was: {response[:500] if response else 'None'}")
            return self._fallback_all_queries(event_data)
        except Exception as e:
            logger.error(f"Error generating all queries: {e}")
            return self._fallback_all_queries(event_data)
    
    def _fallback_all_queries(self, event_data: Dict[str, Any]) -> Dict[str, List[str]]:
        """Fallback queries if AI generation fails."""
        result = {}
        
        # Venue queries
        venue_name = event_data.get('venue_name', '')
        venue_city = event_data.get('venue_city', '')
        if venue_name:
            result['venue'] = [
                f"'{venue_name}' {venue_city} address location",
                f"'{venue_name}' {venue_city} venue Netherlands",
                f"site:google.com/maps '{venue_name}' {venue_city}",
                f"'{venue_name}' concert hall {venue_city} address"
            ]
        
        # Artist queries
        artists = event_data.get('artists', [])
        for artist in artists:
            if artist:
                result[artist] = [
                    f"'{artist}' music artist genre",
                    f"'{artist}' musician social media",
                    f"site:instagram.com '{artist}' music",
                    f"'{artist}' muziek Nederland"
                ]
        
        return result
    
    async def generate_artist_queries(self, artist_name: str, context: Optional[Dict[str, Any]] = None) -> List[str]:
        """
        Generate optimal search queries for finding artist information.
        
        Args:
            artist_name: Name of the artist to search for
            context: Optional context (event info, location, etc.)
            
        Returns:
            List of optimized search queries
        """
        
        context_info = ""
        if context:
            if context.get('event_name'):
                context_info += f"Event: {context['event_name']}. "
            if context.get('location'):
                context_info += f"Location: {context['location']}. "
            if context.get('other_artists'):
                context_info += f"Other artists on lineup: {', '.join(context['other_artists'][:3])}. "
        
        prompt = f"""You are a search query optimization expert. Generate 5-6 highly effective search queries to find information about a music artist.

**Artist to research:** "{artist_name}"

**Context:** {context_info if context_info else "No additional context provided."}

**Goal:** Find the artist's music genre(s) and official social media links (Instagram, Facebook, Bandcamp, Spotify, official website).

**Instructions:**
1. Create diverse search strategies that would work well on search engines
2. Consider that the artist might be:
   - Dutch/European (use relevant language terms if the name suggests this)
   - Electronic/experimental (based on context)
   - Independent/underground (try niche music platforms)
3. Include both English and potentially Dutch terms if the name/context suggests Netherlands
4. Use different search patterns: direct searches, site-specific searches, genre-focused searches
5. Be creative but focused on finding official/reliable sources

**Return only a JSON array of strings (no explanations):**
["query1", "query2", "query3", "query4", "query5", "query6"]

**Example output format:**
["Artist Name music genre official", "site:instagram.com Artist Name", "Artist Name muziek Nederland", "Artist Name electronic music social", "Artist Name bandcamp spotify", "Artist Name official website music"]"""

        try:
            response = await self._call_openrouter_api(prompt)
            if response:
                # Parse the JSON array of queries
                queries = json.loads(response.strip())
                if isinstance(queries, list) and all(isinstance(q, str) for q in queries):
                    # Replace placeholder with actual artist name
                    processed_queries = []
                    for query in queries:
                        processed_query = query.replace("Artist Name", artist_name)
                        processed_queries.append(processed_query)
                    
                    logger.info(f"Generated {len(processed_queries)} queries for artist {artist_name}")
                    return processed_queries
                else:
                    logger.warning(f"Invalid query format from AI for {artist_name}")
                    return self._fallback_artist_queries(artist_name)
            else:
                logger.warning(f"No response from AI query generator for {artist_name}")
                return self._fallback_artist_queries(artist_name)
                
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI-generated queries for {artist_name}: {e}")
            return self._fallback_artist_queries(artist_name)
        except Exception as e:
            logger.error(f"Error generating queries for {artist_name}: {e}")
            return self._fallback_artist_queries(artist_name)
    
    async def generate_venue_queries(self, venue_name: str, city: str, context: Optional[Dict[str, Any]] = None) -> List[str]:
        """
        Generate optimal search queries for finding venue information.
        
        Args:
            venue_name: Name of the venue
            city: City where the venue is located
            context: Optional context (event type, etc.)
            
        Returns:
            List of optimized search queries
        """
        
        context_info = ""
        if context:
            if context.get('event_type'):
                context_info += f"Event type: {context['event_type']}. "
            if context.get('event_name'):
                context_info += f"Event: {context['event_name']}. "
        
        prompt = f"""You are a search query optimization expert. Generate 5-6 highly effective search queries to find information about a venue/location.

**Venue to research:** "{venue_name}" in {city}

**Context:** {context_info if context_info else "No additional context provided."}

**Goal:** Find the venue's exact address and Google Maps URL/location information.

**Instructions:**
1. Create diverse search strategies that would work well on search engines
2. Consider that this might be:
   - A music venue, club, or event space
   - Located in Netherlands (use Dutch terms if appropriate)
   - Might be known by different names or abbreviations
3. Include both English and Dutch terms since it's likely in Netherlands
4. Use different search patterns: direct searches, maps searches, venue directories
5. Focus on finding official location/address information

**Return only a JSON array of strings (no explanations):**
["query1", "query2", "query3", "query4", "query5", "query6"]

**Example output format:**
["Venue Name City address location", "site:google.com/maps Venue Name City", "Venue Name City Netherlands venue", "Venue Name concert hall City", "Venue Name City adres locatie", "Venue Name music venue City address"]"""

        try:
            response = await self._call_openrouter_api(prompt)
            if response:
                # Parse the JSON array of queries
                queries = json.loads(response.strip())
                if isinstance(queries, list) and all(isinstance(q, str) for q in queries):
                    # Replace placeholders with actual names
                    processed_queries = []
                    for query in queries:
                        processed_query = query.replace("Venue Name", venue_name).replace("City", city)
                        processed_queries.append(processed_query)
                    
                    logger.info(f"Generated {len(processed_queries)} queries for venue {venue_name}")
                    return processed_queries
                else:
                    logger.warning(f"Invalid query format from AI for venue {venue_name}")
                    return self._fallback_venue_queries(venue_name, city)
            else:
                logger.warning(f"No response from AI query generator for venue {venue_name}")
                return self._fallback_venue_queries(venue_name, city)
                
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI-generated queries for venue {venue_name}: {e}")
            return self._fallback_venue_queries(venue_name, city)
        except Exception as e:
            logger.error(f"Error generating queries for venue {venue_name}: {e}")
            return self._fallback_venue_queries(venue_name, city)
    
    def _fallback_artist_queries(self, artist_name: str) -> List[str]:
        """Fallback queries if AI generation fails."""
        return [
            f"'{artist_name}' music artist genre",
            f"'{artist_name}' musician social media",
            f"site:instagram.com '{artist_name}' music",
            f"'{artist_name}' bandcamp spotify",
            f"'{artist_name}' muziek Nederland"
        ]
    
    def _fallback_venue_queries(self, venue_name: str, city: str) -> List[str]:
        """Fallback queries if AI generation fails."""
        return [
            f"'{venue_name}' {city} address",
            f"'{venue_name}' {city} venue location",
            f"site:google.com/maps '{venue_name}' {city}",
            f"'{venue_name}' {city} Netherlands venue"
        ]
    
    async def _call_openrouter_api(self, prompt: str) -> Optional[str]:
        """Call OpenRouter API for query generation."""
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
                "temperature": 0.3,  # Slightly more creative for query generation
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
                logger.error(f"OpenRouter API error: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Error calling OpenRouter API: {str(e)}")
            return None
    
    async def close(self):
        """Close HTTP client connections."""
        await self.http_client.aclose()
