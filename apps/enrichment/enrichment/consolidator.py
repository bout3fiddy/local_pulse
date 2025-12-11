"""
Enrichment Consolidator - Strategy-Driven Result Filtering and Consolidation

Purpose:
    Uses YAML strategies and LLM to consolidate enrichment results from multiple providers.
    Adapts consolidation logic based on event type (music, activism, art, etc.).
    
Key Features:
    - Event-type-aware consolidation
    - Pluggable YAML strategies per event type
    - Domain relevance validation
    - Multi-source data consolidation
    - Quality scoring and filtering
    - Coherent description generation
    
Design:
    Loads YAML strategies to get event-type-specific consolidation prompts,
    then uses LLM to analyze raw enrichment results and extract relevant data.
"""

import json
import logging
from typing import Any, Dict, Optional

from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.enrichment.strategy_loader import StrategyLoader

logger = logging.getLogger(__name__)


CONSOLIDATION_PROMPT = """
You are consolidating enrichment data for an entity from an event poster.

POSTER CONTEXT:
- Overall Theme: {overall_theme}
- Atmosphere: {atmosphere}
- Genre Hints: {genre_hints}
- Event Type: {event_type}

ENTITY:
- Name: {entity_name}
- Type: {entity_type}
- Confidence: {confidence}

RAW ENRICHMENT RESULTS FROM DIFFERENT SOURCES:

Spotify Data:
{spotify_data}

Google Custom Search Data:
{google_cse_data}

Google Places Data:
{google_places_data}

YOUR TASKS:

1. **Relevance Check**: Determine if enrichment results are relevant to the poster context
   - Does the data describe the correct entity type? (e.g., musician vs hair product)
   - Is this the right domain? (music vs chemicals vs products)
   - Does it match the event context? (punk band at punk festival, not hair salon)

2. **Filter Wrong-Domain Results**:
   - REJECT if data is about wrong domain (e.g., PFAS chemicals instead of PFAS band)
   - REJECT if data is about different entity type (e.g., actress instead of musician)
   - REJECT if confidence is very low or data is generic/vague

3. **Extract Relevant Information**:
   - Pull out key facts that are actually about this entity
   - Combine information from multiple sources
   - Prioritize data that fits the poster context

4. **Generate Coherent Description**:
   - Write 2-3 sentences describing who/what this entity is
   - Use actual facts from enrichment, not generic statements
   - Make it relevant to someone attending this event

CRITICAL EXAMPLES:

Bad Case - HONEY BLONDE at punk festival getting hair product data:
- Spotify: No results
- Google CSE: "Hair color product, styling, personal care"
- Decision: REJECT (wrong domain, not a band)

Good Case - HONEY BLONDE with actual band data:
- Spotify: Genres: punk, indie rock
- Google CSE: "Punk band from Utrecht, releases on Bandcamp"
- Decision: ACCEPT (correct domain, matches poster context)

        Return JSON with:
        {{
            "is_relevant": true/false,
            "confidence": 0.0-1.0,
            "consolidated_description": "2-3 sentence description using actual facts",
            "key_facts": ["fact1", "fact2", "fact3"],
            "filtered_data": {{
                "spotify": {{
                    "url": "https://open.spotify.com/artist/...",
                    "genres": ["genre1", "genre2"],
                    "followers": 12345,
                    "top_tracks": [{{"name": "Track Name", "url": "https://..."}}]
                }},
                "social_media": {{
                    "website": "https://...",
                    "instagram": "https://instagram.com/...",
                    "facebook": "https://facebook.com/..."
                }},
                "google_places": {{
                    "name": "Venue Name",
                    "address": "Street Address",
                    "phone": "+31...",
                    "website": "https://...",
                    "rating": 4.5,
                    "user_rating_count": 123,
                    "google_maps_uri": "https://maps.google.com/..."
                }}
            }},
            "rejection_reason": "why data was rejected (if not relevant)",
            "domain_match": "music|venue|activism|art|wrong_domain"
        }}
        
        CRITICAL: In filtered_data, include the ACTUAL URLs, Spotify links, social media profiles, and venue details from the raw enrichment.
        Extract these directly from the Spotify/Google CSE/Google Places results provided above.

Be strict about relevance - it's better to reject questionable data than show wrong information.
"""


class EnrichmentConsolidator:
    """
    Strategy-driven enrichment consolidator.
    
    Filters and consolidates enrichment results using event-type-specific strategies.
    """
    
    def __init__(self, openrouter_client: Optional[OpenRouterClient] = None):
        """
        Initialize enrichment consolidator.
        
        @param openrouter_client: OpenRouter client for LLM calls
        @type openrouter_client: Optional[OpenRouterClient]
        """
        self.llm = openrouter_client or OpenRouterClient()
        self.strategy_loader = StrategyLoader()
        logger.info(
            f"Enrichment consolidator initialized with strategies: "
            f"{', '.join(self.strategy_loader.available_event_types())}"
        )
    
    def consolidate_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        entity_confidence: float,
        entity_insights: str,
        vision_context: Dict[str, Any],
        raw_enrichment_results: Dict[str, Any],
        poster_text: str = "",
        context_document: str = ""
    ) -> Dict[str, Any]:
        """
        Use strategy-specific prompts and LLM to consolidate and filter enrichment results.
        
        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param entity_confidence: Entity detection confidence
        @type entity_confidence: float
        @param entity_insights: Entity insights from vision
        @type entity_insights: str
        @param vision_context: Full vision analysis context
        @type vision_context: Dict[str, Any]
        @param raw_enrichment_results: Raw results from providers
        @type raw_enrichment_results: Dict[str, Any]
        @param poster_text: OCR text from the poster
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL
        @type context_document: str
        @return: Consolidated and filtered enrichment
        @rtype: Dict[str, Any]
        """
        # Get event type and load strategy
        event_type = vision_context.get('event_type', 'general')
        
        try:
            strategy = self.strategy_loader.get_strategy(event_type)
            logger.info(
                f"Consolidating {entity_name} ({entity_type}) "
                f"using '{strategy.event_type}' strategy"
            )
        except Exception as e:
            logger.error(f"Failed to load strategy for event_type='{event_type}': {e}")
            return self._error_fallback(entity_name, raw_enrichment_results, str(e))
        
        # Get strategy-specific consolidation prompt
        base_prompt = strategy.get_consolidation_prompt()
        
        if not base_prompt:
            logger.warning(f"No consolidation prompt for strategy '{event_type}'")
            base_prompt = "Consolidate the enrichment data for this entity."
        
        # Extract context elements
        overall_theme = vision_context.get('overall_theme', '')
        atmosphere = ', '.join(vision_context.get('atmosphere_tags', []))
        genre_hints = ', '.join(vision_context.get('genre_hints', []))
        movement_tags = ', '.join(vision_context.get('movement_tags', []))
        art_style_tags = ', '.join(vision_context.get('art_style_tags', []))
        
        # Serialize enrichment data for prompt (with truncation to prevent token limit)
        def truncate_json_string(data: Any, max_chars: int = 5000) -> str:
            """Truncate JSON data to prevent token limit issues."""
            if not data:
                return "No data found"
            json_str = json.dumps(data, indent=2)
            if len(json_str) > max_chars:
                logger.warning(f"Truncating large JSON data: {len(json_str)} chars -> {max_chars} chars")
                return json_str[:max_chars] + "\n... (truncated)"
            return json_str
        
        spotify_data = truncate_json_string(
            raw_enrichment_results.get('spotify'),
            max_chars=3000
        )
        
        google_cse_data = truncate_json_string(
            raw_enrichment_results.get('google_cse'),
            max_chars=8000  # CSE data can be larger but must be capped
        )
        
        google_places_data = truncate_json_string(
            raw_enrichment_results.get('google_places'),
            max_chars=3000
        )
        
        # Truncate poster_text and context_document for prompt
        truncated_poster = poster_text[:500] if poster_text else ''
        truncated_context = context_document[:800] if context_document else ''
        
        # Build full prompt with strategy-specific base + context data
        prompt = f"""{base_prompt}

POSTER CONTEXT:
- Overall Theme: {overall_theme}
- Event Type: {event_type}
- Atmosphere: {atmosphere}
- Genre Hints: {genre_hints}
- Movement Tags: {movement_tags}
- Art Style Tags: {art_style_tags}

POSTER TEXT (OCR):
{truncated_poster if truncated_poster else 'N/A'}

CONTEXT DOCUMENT (scraped from user-provided URL):
{truncated_context if truncated_context else 'N/A'}

ENTITY:
- Name: {entity_name}
- Type: {entity_type}
- Confidence: {entity_confidence}

RAW ENRICHMENT RESULTS FROM DIFFERENT SOURCES:

Spotify Data:
{spotify_data}

Google Custom Search Data:
{google_cse_data}

Google Places Data:
{google_places_data}

Return JSON with:
{{
    "is_relevant": true/false,
    "confidence": 0.0-1.0,
    "consolidated_description": "2-3 sentence description using actual facts",
    "key_facts": ["fact1", "fact2", "fact3"],
    "filtered_data": {{
        "spotify": {{
            "url": "https://open.spotify.com/artist/...",
            "genres": ["genre1", "genre2"],
            "followers": 12345,
            "top_tracks": [{{"name": "Track Name", "url": "https://..."}}]
        }},
        "social_media": {{
            "website": "https://...",
            "instagram": "https://instagram.com/...",
            "facebook": "https://facebook.com/..."
        }},
        "google_places": {{
            "name": "Venue Name",
            "address": "Street Address",
            "phone": "+31...",
            "website": "https://...",
            "rating": 4.5,
            "user_rating_count": 123,
            "google_maps_uri": "https://maps.google.com/..."
        }}
    }},
    "rejection_reason": "why data was rejected (if not relevant)",
    "domain_match": "music|venue|activism|art|wrong_domain"
}}
"""
        
        try:
            logger.info(f"Consolidating enrichment for: {entity_name}")
            
            # Call LLM
            response = self.llm.generate_text(
                prompt,
                max_tokens=2048,
                temperature=0.2  # Low temperature for factual consolidation
            )
            
            # Parse response
            consolidated = self._parse_consolidation_response(
                response,
                entity_name,
                raw_enrichment_results
            )
            
            if consolidated.get('is_relevant'):
                logger.info(
                    f"✅ Accepted enrichment for {entity_name}: "
                    f"{consolidated.get('domain_match')} (confidence={consolidated.get('confidence', 0):.2f})"
                )
            else:
                logger.warning(
                    f"❌ Rejected enrichment for {entity_name}: "
                    f"{consolidated.get('rejection_reason', 'Unknown reason')}"
                )
            
            return consolidated
            
        except Exception as e:
            logger.error(f"Consolidation failed for {entity_name}: {e}")
            # Return rejection on error
            return self._error_fallback(entity_name, raw_enrichment_results, str(e))
    
    def _infer_event_type(self, vision_context: Dict[str, Any]) -> str:
        """
        Infer event type from vision context.
        
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @return: Event type
        @rtype: str
        """
        theme = vision_context.get('overall_theme', '').lower()
        
        if any(word in theme for word in ['music', 'concert', 'festival']):
            return 'music'
        elif any(word in theme for word in ['activism', 'protest', 'demonstration']):
            return 'activism'
        elif any(word in theme for word in ['art', 'illustration', 'exhibition']):
            return 'art'
        elif any(word in theme for word in ['workshop', 'class', 'seminar']):
            return 'educational'
        else:
            return 'general'
    
    def _parse_consolidation_response(
        self,
        response: str,
        entity_name: str,
        raw_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Parse LLM consolidation response.
        
        @param response: Raw LLM response
        @type response: str
        @param entity_name: Entity name (for fallback)
        @type entity_name: str
        @param raw_results: Raw enrichment results (for fallback)
        @type raw_results: Dict[str, Any]
        @return: Parsed consolidation
        @rtype: Dict[str, Any]
        """
        # Clean response
        cleaned = response.strip()
        
        # Remove markdown code fences
        if cleaned.startswith("```"):
            lines = cleaned.split('\n')
            cleaned = '\n'.join(lines[1:-1]) if len(lines) > 2 else cleaned
        
        try:
            # Extract JSON
            import re
            json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
            if json_match:
                consolidated = json.loads(json_match.group())
                return consolidated
            else:
                logger.warning(f"No JSON found in consolidation response for {entity_name}")
                return self._error_fallback(entity_name, raw_results, "No JSON in response")
                
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse consolidation JSON for {entity_name}: {e}")
            return self._error_fallback(entity_name, raw_results, f"JSON parse error: {e}")
    
    def _error_fallback(
        self,
        entity_name: str,
        raw_results: Dict[str, Any],
        error_msg: str
    ) -> Dict[str, Any]:
        """
        Generate fallback result when consolidation fails.
        
        @param entity_name: Entity name
        @type entity_name: str
        @param raw_results: Raw enrichment results
        @type raw_results: Dict[str, Any]
        @param error_msg: Error message
        @type error_msg: str
        @return: Fallback result
        @rtype: Dict[str, Any]
        """
        return {
            "is_relevant": False,
            "confidence": 0.0,
            "consolidated_description": "",
            "key_facts": [],
            "filtered_data": {},
            "rejection_reason": f"Consolidation failed: {error_msg}",
            "domain_match": "error"
        }

