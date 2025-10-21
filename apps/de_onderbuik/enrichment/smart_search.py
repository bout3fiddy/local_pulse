"""
Smart Search Query Builder - Strategy-Driven Query Generation

Purpose:
    Generates context-aware search queries using YAML-based strategies.
    Adapts queries based on event type (music, activism, art, etc.).
    
Key Features:
    - Event-type-aware query generation
    - Pluggable YAML strategies per event type
    - Entity type disambiguation (HONEY BLONDE band vs hair product)
    - Location context integration
    - Exclusion terms for known ambiguous entities
    
Design:
    Loads YAML strategies and generates queries using templates
    with context-specific tags (genre_hints, movement_tags, etc.).
"""

import json
import logging
from typing import Any, Dict, List, Optional

from apps.de_onderbuik.core.openrouter import OpenRouterClient
from apps.de_onderbuik.enrichment.strategy_loader import StrategyLoader

logger = logging.getLogger(__name__)


QUERY_GENERATION_PROMPT = """
You are generating search queries for enriching an entity from an event poster.

POSTER CONTEXT:
- Poster Text: {poster_text}
- Overall Theme: {overall_theme}
- Atmosphere: {atmosphere}
- Genre Hints: {genre_hints}
- Event Type: {event_type}

ENTITY TO ENRICH:
- Name: {entity_name}
- Type: {entity_type}
- Confidence: {confidence}
- Insights: {insights}

YOUR TASK:
Generate optimized search queries for different enrichment providers to avoid domain mismatches.

IMPORTANT CONSIDERATIONS:
1. Add disambiguation terms to avoid wrong domains (e.g., "PFAS band" not "PFAS chemical")
2. Include entity type qualifiers (musician, venue, organization, etc.)
3. Add location context if venue or local entity (Utrecht, Amsterdam, etc.)
4. Use genre hints for music entities (doom metal, punk, jazz, etc.)
5. Add exclusion terms for known ambiguous names (e.g., "-hair -product" for band names)

EXAMPLES:
- For "HONEY BLONDE" (Musician) at punk festival → "HONEY BLONDE punk band musician -hair -product -shampoo"
- For "PFAS" (Musician) at electronic event → "PFAS band musician electronic -chemical -pollution -environment"
- For "TivoliVredenburg" (Venue) → "TivoliVredenburg venue concert hall Utrecht Netherlands"
- For "Jane Smith" (Artist) at illustration market → "Jane Smith illustrator artist Netherlands -actress -singer"

Return JSON with:
{{
    "spotify_query": "query for Spotify (only if musical entity, else empty)",
    "google_cse_query": "query for Google Custom Search (general web info)",
    "google_places_query": "query for Google Places (only if venue, else empty)",
    "exclusion_terms": ["term1", "term2"],
    "inclusion_terms": ["term1", "term2"],
    "domain_hints": ["music", "venue", "activism", etc],
    "reasoning": "brief explanation of query strategy"
}}
"""


class SmartSearchQueryBuilder:
    """
    Strategy-driven search query builder for enrichment.
    
    Generates context-aware queries based on event type using YAML strategies.
    """
    
    def __init__(self, openrouter_client: Optional[OpenRouterClient] = None):
        """
        Initialize smart search query builder.
        
        @param openrouter_client: OpenRouter client for LLM calls (fallback)
        @type openrouter_client: Optional[OpenRouterClient]
        """
        self.llm = openrouter_client or OpenRouterClient()
        self.strategy_loader = StrategyLoader()
        logger.info(
            f"Smart search query builder initialized with strategies: "
            f"{', '.join(self.strategy_loader.available_event_types())}"
        )
    
    def generate_contextual_query(
        self,
        entity_name: str,
        entity_type: str,
        vision_context: Dict[str, Any],
        poster_text: str,
        entity_confidence: float = 1.0,
        entity_insights: str = ""
    ) -> Dict[str, Any]:
        """
        Generate context-aware search queries using YAML strategies.
        
        @param entity_name: Name of entity to search for
        @type entity_name: str
        @param entity_type: Type of entity (Musician, Venue, etc.)
        @type entity_type: str
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @param poster_text: Full poster text
        @type poster_text: str
        @param entity_confidence: Entity detection confidence
        @type entity_confidence: float
        @param entity_insights: Entity insights from vision model
        @type entity_insights: str
        @return: Generated search queries for different providers
        @rtype: Dict[str, Any]
        """
        # Get event type from vision context
        event_type = vision_context.get('event_type', 'general')
        
        # Load appropriate strategy
        try:
            strategy = self.strategy_loader.get_strategy(event_type)
            logger.info(
                f"Generating queries for {entity_name} ({entity_type}) "
                f"using '{strategy.event_type}' strategy"
            )
        except Exception as e:
            logger.error(f"Failed to load strategy for event_type='{event_type}': {e}")
            return self._fallback_query(entity_name, entity_type)
        
        # Generate queries using strategy rules
        queries = {}
        
        # Spotify query
        if strategy.is_provider_enabled('spotify', entity_type):
            queries['spotify_query'] = self._build_query_from_strategy(
                strategy, 'spotify', entity_name, entity_type, vision_context
            )
        else:
            queries['spotify_query'] = ""
        
        # Google CSE query
        if strategy.is_provider_enabled('google_cse', entity_type):
            queries['google_cse_query'] = self._build_query_from_strategy(
                strategy, 'google_cse', entity_name, entity_type, vision_context
            )
        else:
            queries['google_cse_query'] = ""
        
        # Google Places query
        if strategy.is_provider_enabled('google_places', entity_type):
            queries['google_places_query'] = self._build_query_from_strategy(
                strategy, 'google_places', entity_name, entity_type, vision_context
            )
        else:
            queries['google_places_query'] = ""
        
        queries['strategy_used'] = strategy.event_type
        
        logger.info(
            f"Generated queries for {entity_name}: "
            f"spotify={bool(queries.get('spotify_query'))}, "
            f"cse={bool(queries.get('google_cse_query'))}, "
            f"places={bool(queries.get('google_places_query'))}"
        )
        
        return queries
    
    def _build_query_from_strategy(
        self,
        strategy,
        provider: str,
        entity_name: str,
        entity_type: str,
        vision_context: Dict[str, Any]
    ) -> str:
        """
        Build query using strategy template and context.
        
        @param strategy: Enrichment strategy
        @type strategy: EnrichmentStrategy
        @param provider: Provider name
        @type provider: str
        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Constructed query string
        @rtype: str
        """
        # Get query template
        template = strategy.get_query_template(provider)
        
        if not template:
            return f"{entity_name} {entity_type}"
        
        # Build query from template
        query = template.format(
            entity_name=entity_name,
            entity_type=entity_type,
            location=""  # Will be extracted if needed
        )
        
        # Add genre hints if strategy specifies
        if strategy.should_add_genre_hints(provider):
            genre_hints = vision_context.get('genre_hints', [])
            if genre_hints:
                query += " " + " ".join(genre_hints[:2])
        
        # Add movement tags if strategy specifies (for activism)
        if strategy.should_add_movement_tags(provider):
            movement_tags = vision_context.get('movement_tags', [])
            if movement_tags:
                query += " " + " ".join(movement_tags[:2])
        
        # Add art style tags if strategy specifies (for art)
        if strategy.should_add_art_style_tags(provider):
            art_style_tags = vision_context.get('art_style_tags', [])
            if art_style_tags:
                query += " " + " ".join(art_style_tags[:2])
        
        # Add location if strategy specifies
        if strategy.should_add_location(provider):
            # Try to extract location from vision context
            location = self._extract_location(vision_context)
            if location:
                query += f" {location}"
        
        return query.strip()
    
    def _extract_location(self, vision_context: Dict[str, Any]) -> str:
        """
        Extract location from vision context.
        
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Location string or empty
        @rtype: str
        """
        # Check notable clues for city names
        notable_clues = vision_context.get('notable_clues', [])
        common_cities = ['utrecht', 'amsterdam', 'rotterdam', 'den haag', 'eindhoven']
        
        for clue in notable_clues:
            clue_lower = clue.lower()
            for city in common_cities:
                if city in clue_lower:
                    return city.title()
        
        return ""
    
    def _infer_event_type(self, vision_context: Dict[str, Any]) -> str:
        """
        Infer event type from vision context.
        
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Event type (music, activism, art, etc.)
        @rtype: str
        """
        theme = vision_context.get('overall_theme', '').lower()
        genre_hints = vision_context.get('genre_hints', [])
        
        # Simple keyword-based inference
        if any(word in theme for word in ['music', 'concert', 'festival', 'band']):
            return 'music'
        elif any(word in theme for word in ['activism', 'protest', 'demonstration', 'march']):
            return 'activism'
        elif any(word in theme for word in ['art', 'illustration', 'exhibition', 'gallery']):
            return 'art'
        elif any(word in theme for word in ['workshop', 'class', 'seminar', 'talk']):
            return 'educational'
        elif any(word in theme for word in ['market', 'fair', 'bazaar']):
            return 'market'
        else:
            return 'general'
    
    def _parse_query_response(
        self,
        response: str,
        entity_name: str,
        entity_type: str
    ) -> Dict[str, Any]:
        """
        Parse LLM query generation response.
        
        @param response: Raw LLM response
        @type response: str
        @param entity_name: Entity name (for fallback)
        @type entity_name: str
        @param entity_type: Entity type (for fallback)
        @type entity_type: str
        @return: Parsed queries
        @rtype: Dict[str, Any]
        """
        # Clean response
        cleaned = response.strip()
        
        # Remove markdown code fences
        if cleaned.startswith("```"):
            lines = cleaned.split('\n')
            cleaned = '\n'.join(lines[1:-1]) if len(lines) > 2 else cleaned
        
        try:
            # Try to find JSON in response
            import re
            json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
            if json_match:
                queries = json.loads(json_match.group())
                return queries
            else:
                logger.warning(f"No JSON found in query response for {entity_name}")
                return self._fallback_query(entity_name, entity_type)
                
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse query JSON for {entity_name}: {e}")
            return self._fallback_query(entity_name, entity_type)
    
    def _fallback_query(self, entity_name: str, entity_type: str) -> Dict[str, Any]:
        """
        Generate simple fallback query if LLM fails.
        
        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @return: Simple query structure
        @rtype: Dict[str, Any]
        """
        return {
            "spotify_query": f"{entity_name} {entity_type}" if entity_type == "Musician" else "",
            "google_cse_query": f"{entity_name} {entity_type}",
            "google_places_query": f"{entity_name}" if entity_type == "Venue" else "",
            "exclusion_terms": [],
            "inclusion_terms": [entity_type.lower()],
            "domain_hints": ["general"],
            "reasoning": "Fallback query (LLM generation failed)"
        }

