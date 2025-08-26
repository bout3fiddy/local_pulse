"""
Intelligent query builder for Tavily searches using LLM-powered query construction.

Uses LLM to create optimized search queries that target specific enrichment goals.
"""
import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List, Optional, Tuple
import json

from de_onderbuik.clients.llm.openrouter_client import OpenRouterClient
from de_onderbuik.search.core.query_strategies import QueryStrategies

logger = get_logger(__name__)


class IntelligentQueryBuilder:
    """
    LLM-powered query builder for targeted entity enrichment searches.
    
    Uses a lightweight LLM to construct optimal search queries based on:
    - Entity type (artist, venue, event)
    - Enrichment goals (biography, genres, popularity, location)
    - Context information (location, event details)
    """
    
    def __init__(self, llm_client: Optional[OpenRouterClient] = None):
        """
        Initialize the intelligent query builder.
        
        Args:
            llm_client: OpenRouter client for query construction
        """
        self.llm_client = llm_client or self._create_default_client()
        
        # Use external query strategies configuration
        self.enrichment_strategies = QueryStrategies.get_all_strategies()
        # Convert EntityStrategy objects to dictionary format for compatibility
        self.enrichment_strategies = {
            entity_type: strategy.enrichment_goals 
            for entity_type, strategy in self.enrichment_strategies.items()
        }
    
    def _create_default_client(self) -> Optional[OpenRouterClient]:
        """Create default OpenRouter client for query construction."""
        import os
        api_key = os.getenv("OPENROUTER_API_KEY")
        if api_key:
            return OpenRouterClient(api_key)
        return None
    
    async def build_enrichment_queries(self, entity_name: str, entity_type: str, 
                                     context: Optional[Dict[str, Any]] = None,
                                     enrichment_goals: Optional[List[str]] = None) -> List[Dict[str, str]]:
        """
        Build multiple targeted queries for entity enrichment.
        
        Args:
            entity_name: Name of the entity to search for
            entity_type: Type of entity ('artist', 'venue', 'event')
            context: Optional context information (location, event details)
            enrichment_goals: Specific enrichment goals to target
            
        Returns:
            List of query dictionaries with 'query', 'goal', and 'priority'
        """
        # Use default goals if none specified
        if not enrichment_goals:
            enrichment_goals = self._get_default_goals(entity_type)
        
        # Build LLM prompt for query construction
        prompt = self._build_query_construction_prompt(
            entity_name, entity_type, context, enrichment_goals
        )
        
        try:
            # Use LLM if available, otherwise use fallback
            if self.llm_client:
                # Get LLM response
                response = await self.llm_client.generate_async(
                    prompt=prompt,
                    max_tokens=800,
                    temperature=0.3  # Low temperature for consistent query structure
                )
                
                # Parse the structured response
                queries = self._parse_query_response(response, enrichment_goals)
                
                # Add fallback queries if LLM fails
                if not queries:
                    logger.warning(f"LLM query construction failed, using fallback for {entity_name}")
                    queries = self._build_fallback_queries(entity_name, entity_type, enrichment_goals)
                
                return queries
            else:
                # No LLM client available, use fallback
                logger.info(f"No LLM client available, using fallback queries for {entity_name}")
                return self._build_fallback_queries(entity_name, entity_type, enrichment_goals)
            
        except Exception as e:
            logger.error(f"Query construction failed: {e}")
            # Return fallback queries
            return self._build_fallback_queries(entity_name, entity_type, enrichment_goals)
    
    def _build_query_construction_prompt(self, entity_name: str, entity_type: str,
                                       context: Optional[Dict[str, Any]],
                                       enrichment_goals: List[str]) -> str:
        """Build the LLM prompt for query construction."""
        context_info = ""
        if context:
            if context.get('location'):
                context_info += f"Location context: {context['location']}\n"
            if context.get('event_name'):
                context_info += f"Event context: {context['event_name']}\n"
            if context.get('date'):
                context_info += f"Date context: {context['date']}\n"
        
        goals_list = '\n'.join([f"- {goal}" for goal in enrichment_goals])
        
        return f"""You are a search query optimization expert. Create targeted web search queries for entity enrichment.

Entity: "{entity_name}"
Entity Type: {entity_type}
{context_info}

Enrichment Goals:
{goals_list}

INSTRUCTIONS:
1. Create optimized search queries for each enrichment goal
2. Queries should be specific but not overly restrictive
3. Include relevant keywords that improve search precision
4. Consider the entity type and context when constructing queries
5. Each query should target ONE specific enrichment goal

RESPONSE FORMAT (JSON):
{{
  "queries": [
    {{
      "goal": "biography",
      "query": "\"The Bug Club\" band biography history formation members",
      "priority": "high"
    }},
    {{
      "goal": "genres", 
      "query": "\"The Bug Club\" music genre style indie rock",
      "priority": "high"
    }}
  ]
}}

Create queries that will help find comprehensive information about this {entity_type}:"""
    
    def _parse_query_response(self, response: Dict[str, Any], 
                             enrichment_goals: List[str]) -> List[Dict[str, str]]:
        """Parse the LLM response and extract queries."""
        try:
            # Extract content from different possible response formats
            content = ""
            if isinstance(response, dict):
                if 'choices' in response and len(response['choices']) > 0:
                    content = response['choices'][0].get('message', {}).get('content', '')
                elif 'content' in response:
                    content = response['content']
                elif 'text' in response:
                    content = response['text']
            elif isinstance(response, str):
                content = response
            
            if not content:
                return []
            
            # Try to parse JSON from the content
            # Look for JSON block in the response
            json_start = content.find('{')
            json_end = content.rfind('}') + 1
            
            if json_start >= 0 and json_end > json_start:
                json_str = content[json_start:json_end]
                parsed = json.loads(json_str)
                
                if 'queries' in parsed and isinstance(parsed['queries'], list):
                    return parsed['queries']
            
            # If JSON parsing fails, try to extract queries manually
            return self._extract_queries_from_text(content, enrichment_goals)
            
        except Exception as e:
            logger.warning(f"Failed to parse query response: {e}")
            return []
    
    def _extract_queries_from_text(self, content: str, 
                                  enrichment_goals: List[str]) -> List[Dict[str, str]]:
        """Extract queries from plain text response."""
        queries = []
        lines = content.split('\n')
        
        for line in lines:
            line = line.strip()
            if ':' in line and any(goal in line.lower() for goal in enrichment_goals):
                parts = line.split(':', 1)
                if len(parts) == 2:
                    goal = parts[0].strip().lower()
                    query = parts[1].strip().strip('"')
                    
                    if goal in enrichment_goals:
                        queries.append({
                            'goal': goal,
                            'query': query,
                            'priority': 'medium'
                        })
        
        return queries
    
    def _build_fallback_queries(self, entity_name: str, entity_type: str,
                               enrichment_goals: List[str]) -> List[Dict[str, str]]:
        """Build fallback queries when LLM fails."""
        queries = []
        strategies = self.enrichment_strategies.get(entity_type, {})
        
        for goal in enrichment_goals:
            if goal in strategies:
                # Build basic query with strategy keywords
                query = f'"{entity_name}" {strategies[goal]}'
                queries.append({
                    'goal': goal,
                    'query': query,
                    'priority': 'medium'
                })
            else:
                # Basic fallback
                queries.append({
                    'goal': goal,
                    'query': f'"{entity_name}" {goal}',
                    'priority': 'low'
                })
        
        return queries
    
    def _get_default_goals(self, entity_type: str) -> List[str]:
        """Get default enrichment goals for entity type."""
        defaults = {
            # Music entities
            'artist': ['biography', 'genres', 'spotify', 'popularity'],
            
            # Sports entities  
            'athlete': ['biography', 'sport', 'records', 'team'],
            'sports_team': ['roster', 'history', 'league', 'statistics'],
            
            # Speaker/presenter entities
            'speaker': ['biography', 'expertise', 'talks', 'affiliation'],
            'author': ['biography', 'books', 'genre', 'awards'],
            
            # Venue types
            'venue': ['location', 'capacity', 'type'],
            'sports_venue': ['location', 'capacity', 'sports', 'facilities'],
            'conference_venue': ['location', 'capacity', 'facilities', 'services'],
            
            # Event categories
            'music_event': ['lineup', 'genre', 'tickets', 'schedule'],
            'sports_event': ['participants', 'sport', 'schedule', 'tickets'],
            'conference': ['speakers', 'topics', 'schedule', 'registration'],
            'workshop': ['instructor', 'topics', 'schedule', 'registration'],
            'exhibition': ['artists', 'theme', 'schedule', 'gallery_info'],
            'food_event': ['vendors', 'cuisine', 'schedule', 'location']
        }
        return defaults.get(entity_type, ['biography'])
    
    async def build_multi_source_queries(self, entity_name: str, entity_type: str,
                                        sources: List[str],
                                        context: Optional[Dict[str, Any]] = None) -> List[Dict[str, str]]:
        """
        Build queries targeting specific sources (Spotify, Bandcamp, etc.).
        
        Args:
            entity_name: Name of the entity
            entity_type: Type of entity
            sources: List of target sources ('spotify', 'bandcamp', 'instagram', etc.)
            context: Optional context information
            
        Returns:
            List of source-specific queries
        """
        queries = []
        
        # Build source strategies based on entity type
        source_strategies = {}
        
        if entity_type in ['artist', 'music_event']:
            # Music-specific sources
            source_strategies.update({
                'spotify': f'"{entity_name}" spotify artist profile',
                'bandcamp': f'"{entity_name}" bandcamp music',
                'soundcloud': f'"{entity_name}" soundcloud',
                'musicbrainz': f'"{entity_name}" musicbrainz database',
                'last.fm': f'"{entity_name}" last.fm',
                'allmusic': f'"{entity_name}" allmusic biography'
            })
        
        elif entity_type in ['athlete', 'sports_team', 'sports_event']:
            # Sports-specific sources
            source_strategies.update({
                'espn': f'"{entity_name}" ESPN sports profile',
                'sports_reference': f'"{entity_name}" sports-reference statistics',
                'official_league': f'"{entity_name}" official league website',
                'team_website': f'"{entity_name}" official team website',
                'athlete_bio': f'"{entity_name}" athlete biography profile'
            })
        
        elif entity_type in ['speaker', 'author', 'conference', 'workshop']:
            # Professional/academic sources
            source_strategies.update({
                'linkedin': f'"{entity_name}" linkedin professional profile',
                'academia': f'"{entity_name}" academia.edu research',
                'google_scholar': f'"{entity_name}" google scholar publications',
                'researchgate': f'"{entity_name}" researchgate profile',
                'university': f'"{entity_name}" university faculty profile',
                'goodreads': f'"{entity_name}" goodreads author' if entity_type == 'author' else None
            })
        
        elif entity_type in ['exhibition', 'gallery_event']:
            # Art/exhibition sources
            source_strategies.update({
                'artnet': f'"{entity_name}" artnet artist profile',
                'museum': f'"{entity_name}" museum exhibition',
                'gallery': f'"{entity_name}" art gallery',
                'artist_website': f'"{entity_name}" artist official website'
            })
        
        # Common social media sources for all entity types
        source_strategies.update({
            'instagram': f'"{entity_name}" instagram official',
            'wikipedia': f'"{entity_name}" wikipedia',
            'youtube': f'"{entity_name}" youtube channel',
            'facebook': f'"{entity_name}" facebook page',
            'twitter': f'"{entity_name}" twitter',
            'official_website': f'"{entity_name}" official website'
        })
        
        # Filter out None values
        source_strategies = {k: v for k, v in source_strategies.items() if v is not None}
        
        for source in sources:
            if source in source_strategies:
                queries.append({
                    'goal': f'{source}_profile',
                    'query': source_strategies[source],
                    'priority': 'high',
                    'source': source
                })
        
        return queries
    
    def optimize_query_for_location(self, base_query: str, location: str) -> str:
        """Add location context to improve search precision."""
        # Don't add location if it's already in the query
        if location.lower() in base_query.lower():
            return base_query
        
        # Add location context strategically
        return f"{base_query} {location}"
    
    def detect_entity_types_from_context(self, context: Dict[str, Any]) -> List[str]:
        """
        Intelligently detect entity types based on context information.
        
        Args:
            context: Context information from event data
            
        Returns:
            List of detected entity types
        """
        detected_types = []
        
        # Check for music indicators
        music_keywords = ['artist', 'band', 'musician', 'concert', 'festival', 'album', 'song']
        if any(keyword in str(context).lower() for keyword in music_keywords):
            if 'artists' in context or 'lineup' in context:
                detected_types.append('artist')
            detected_types.append('music_event')
        
        # Check for sports indicators
        sports_keywords = ['game', 'match', 'tournament', 'championship', 'team', 'player', 'athlete', 'sport']
        if any(keyword in str(context).lower() for keyword in sports_keywords):
            if 'teams' in context or 'players' in context:
                detected_types.extend(['athlete', 'sports_team'])
            detected_types.append('sports_event')
        
        # Check for conference/workshop indicators
        conference_keywords = ['conference', 'workshop', 'seminar', 'talk', 'presentation', 'speaker', 'keynote']
        if any(keyword in str(context).lower() for keyword in conference_keywords):
            if 'speakers' in context or 'presenters' in context:
                detected_types.append('speaker')
            if 'workshop' in str(context).lower():
                detected_types.append('workshop')
            else:
                detected_types.append('conference')
        
        # Check for exhibition indicators
        exhibition_keywords = ['exhibition', 'gallery', 'museum', 'art', 'artist', 'painting', 'sculpture']
        if any(keyword in str(context).lower() for keyword in exhibition_keywords):
            detected_types.extend(['exhibition', 'artist'])
        
        # Check for food event indicators
        food_keywords = ['food', 'restaurant', 'chef', 'cuisine', 'market', 'festival', 'vendor']
        if any(keyword in str(context).lower() for keyword in food_keywords):
            detected_types.append('food_event')
        
        # Default fallback
        if not detected_types:
            detected_types = ['event']
        
        return list(set(detected_types))  # Remove duplicates
    
    async def build_context_aware_queries(self, entity_name: str, context: Dict[str, Any]) -> List[Dict[str, str]]:
        """
        Build queries by automatically detecting entity types from context.
        
        Args:
            entity_name: Name of the entity
            context: Event context information
            
        Returns:
            List of context-aware queries
        """
        detected_types = self.detect_entity_types_from_context(context)
        all_queries = []
        
        for entity_type in detected_types:
            goals = self._get_default_goals(entity_type)
            type_queries = await self.build_enrichment_queries(
                entity_name=entity_name,
                entity_type=entity_type,
                context=context,
                enrichment_goals=goals
            )
            all_queries.extend(type_queries)
        
        return all_queries
    
    def get_supported_enrichment_goals(self, entity_type: str) -> List[str]:
        """Get all supported enrichment goals for an entity type."""
        return list(self.enrichment_strategies.get(entity_type, {}).keys())
    
    def get_supported_entity_types(self) -> List[str]:
        """Get all supported entity types."""
        return list(self.enrichment_strategies.keys())