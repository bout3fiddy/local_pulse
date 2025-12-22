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
from typing import Any, Dict, List, Optional

from apps.enrichment.core.openrouter import OpenRouterClient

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

Web Search Data:
{web_search_data}

Google Places Data:
{google_places_data}

YOUR TASKS:

1. **Relevance Check**: Determine if enrichment results are relevant to the poster context
   - Does the data describe the correct entity type? (e.g., musician vs hair product)
   - Is this the right domain? (music vs chemicals vs products)
   - Does it match the event context? (punk band at punk festival, not hair salon)

2. **Spotify Name Validation**: For entities with Spotify data, validate that the Spotify artist name matches the entity name
   - CRITICAL: Only include Spotify data in filtered_data if the Spotify artist name matches the entity name
   - REJECT Spotify data if artist name doesn't match entity name (e.g., entity "xyz" matched to wrong artist "abc")
   - Use fuzzy matching threshold of 0.75 minimum similarity
   - Exact matches or exact substring matches are preferred
   - If Spotify name doesn't match: Set filtered_data.spotify to null/empty, but keep other valid data (social_media, web_search, etc.)
   - The entity can still be is_relevant=true even if Spotify data is rejected - other enrichment data may be valid

3. **Spotify Profile Validation**: For entities with Spotify data, validate that the profile has meaningful content
   - CRITICAL: Only include Spotify data if the profile has:
     * At least one top track, OR
     * At least one album, OR
     * At least 10 followers AND popularity >= 5
   - REJECT empty Spotify profiles (no tracks, no albums, minimal followers)
   - If Spotify profile is empty: Set filtered_data.spotify to null/empty
   - The entity can still be is_relevant=true even if Spotify data is rejected

4. **Filter Wrong-Domain Results**:
   - REJECT if data is about wrong domain (e.g., PFAS chemicals instead of PFAS band)
   - REJECT if data is about different entity type (e.g., actress instead of musician)
   - REJECT if confidence is very low or data is generic/vague

5. **Extract Relevant Information**:
   - Pull out key facts that are actually about this entity
   - Combine information from multiple sources
   - Prioritize data that fits the poster context

6. **Generate Coherent Description**:
   - Write 2-3 sentences describing who/what this entity is
   - Use actual facts from enrichment, not generic statements
   - Make it relevant to someone attending this event

CRITICAL EXAMPLES:

Bad Case - Entity "xyz" at music festival getting wrong domain data:
- Spotify: No results
- Web Search: "Product data, unrelated domain"
- Decision: REJECT (wrong domain, not a musical entity)

Good Case - Entity "xyz" with actual correct data:
- Spotify: Genres: punk, indie rock (artist name matches entity name)
- Web Search: "Music entity information, correct domain"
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
        
        CRITICAL: 
        - In filtered_data, include the ACTUAL URLs, Spotify links, social media profiles, and venue details from the raw enrichment
        - Extract these directly from the Spotify/Web Search/Google Places results provided above
        - Validate Spotify artist names match entity names strictly - if name doesn't match, exclude Spotify from filtered_data
        - If Spotify artist name doesn't match entity name, set filtered_data.spotify to null/empty (don't include it)
        - Validate Spotify profiles have meaningful content (tracks, albums, or sufficient followers/popularity)
        - If Spotify profile is empty (no tracks, no albums, minimal followers), set filtered_data.spotify to null/empty
        - Other enrichment data (social_media, web_search, google_places) can still be included if valid
        - An entity can be relevant (is_relevant=true) even if Spotify data is rejected - only exclude Spotify, not the whole entity
        - Be strict about relevance - it's better to reject questionable data than show wrong information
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
        logger.info("Enrichment consolidator initialized")
    
    def consolidate_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        entity_confidence: float,
        _entity_insights: str,  # Unused parameter kept for API compatibility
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
        @param _entity_insights: Entity insights from vision (unused, kept for API compatibility)
        @type _entity_insights: str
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
        # Get event type for context
        event_type = vision_context.get('event_type', 'general')
        logger.info(
            f"Consolidating {entity_name} ({entity_type}) "
            f"for event type '{event_type}'"
        )
        
        # Use generic consolidation prompt
        base_prompt = CONSOLIDATION_PROMPT
        
        # Extract context elements
        overall_theme = vision_context.get('overall_theme', '')
        atmosphere = ', '.join(vision_context.get('atmosphere_tags', []))
        genre_hints = ', '.join(vision_context.get('genre_hints', []))
        movement_tags = ', '.join(vision_context.get('movement_tags', []))
        art_style_tags = ', '.join(vision_context.get('art_style_tags', []))
        
        # Serialize enrichment data for prompt (no truncation - trust large context windows)
        def serialize_json_data(data: Any) -> str:
            """
            Serialize JSON data for prompt inclusion.
            
            No truncation applied - Gemini models have 1M+ token context windows.
            Full enrichment data is needed for accurate consolidation.
            
            @param data: Data to serialize
            @type data: Any
            @return: JSON string representation
            @rtype: str
            """
            if not data:
                return "No data found"
            return json.dumps(data, indent=2)
        
        spotify_data = serialize_json_data(raw_enrichment_results.get('spotify'))
        web_search_data = serialize_json_data(raw_enrichment_results.get('web_search') or raw_enrichment_results.get('exa') or raw_enrichment_results.get('google_cse'))
        google_places_data = serialize_json_data(raw_enrichment_results.get('google_places'))
        
        # Truncate poster_text and context_document only if extremely large
        # Most OCR text is <10K chars, most context docs are <50K chars
        MAX_POSTER_TEXT_CHARS = 10_000
        MAX_CONTEXT_DOCUMENT_CHARS = 50_000
        
        truncated_poster = (
            poster_text[:MAX_POSTER_TEXT_CHARS] 
            if poster_text and len(poster_text) > MAX_POSTER_TEXT_CHARS 
            else (poster_text or '')
        )
        truncated_context = (
            context_document[:MAX_CONTEXT_DOCUMENT_CHARS] 
            if context_document and len(context_document) > MAX_CONTEXT_DOCUMENT_CHARS 
            else (context_document or '')
        )
        
        if poster_text and len(poster_text) > MAX_POSTER_TEXT_CHARS:
            logger.info(
                f"Poster text truncated: {len(poster_text):,} chars -> {MAX_POSTER_TEXT_CHARS:,} chars "
                f"(entity: {entity_name})"
            )
        if context_document and len(context_document) > MAX_CONTEXT_DOCUMENT_CHARS:
            logger.info(
                f"Context document truncated: {len(context_document):,} chars -> {MAX_CONTEXT_DOCUMENT_CHARS:,} chars "
                f"(entity: {entity_name})"
            )
        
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

Web Search Data:
{web_search_data}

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
        
        # Safeguard: Warn if prompt is extremely large (should rarely happen)
        MAX_PROMPT_CHARS = 500_000  # ~125K tokens, well under 1M token limit
        prompt_length = len(prompt)
        if prompt_length > MAX_PROMPT_CHARS:
            logger.warning(
                f"Prompt exceeds {MAX_PROMPT_CHARS:,} chars ({prompt_length:,} chars, "
                f"~{prompt_length // 4:,} tokens) for entity {entity_name}. "
                f"This is still within model limits but may impact cost."
            )
        
        try:
            logger.info(f"Consolidating enrichment for: {entity_name} (prompt: {prompt_length:,} chars, ~{prompt_length // 4:,} tokens)")
            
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
    
    def consolidate_and_screen_batch(
        self,
        entities: List[Dict[str, Any]],
        vision_context: Dict[str, Any],
        events: List[Dict[str, Any]],
        poster_text: str,
        context_document: str
    ) -> List[Dict[str, Any]]:
        """
        Consolidate and screen ALL entities in a single LLM call.
        
        For each entity:
        - Validates enrichment data is relevant
        - Validates Spotify artist name matches entity name
        - Filters out irrelevant entities (albums, songs, etc.)
        - Returns consolidated description and filtered data
        
        @param entities: List of entities with raw enrichment data
        @type entities: List[Dict[str, Any]]
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @param events: List of events extracted from poster
        @type events: List[Dict[str, Any]]
        @param poster_text: OCR text from the poster
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL
        @type context_document: str
        @return: List of consolidated entities (filtered and validated)
        @rtype: List[Dict[str, Any]]
        """
        if not entities:
            return []
        
        # Get event type for context
        event_type = vision_context.get('event_type', 'general')
        logger.info(
            f"Batch consolidating {len(entities)} entities "
            f"for event type '{event_type}'"
        )
        
        # Extract context elements
        overall_theme = vision_context.get('overall_theme', '')
        atmosphere = ', '.join(vision_context.get('atmosphere_tags', []))
        genre_hints = ', '.join(vision_context.get('genre_hints', []))
        movement_tags = ', '.join(vision_context.get('movement_tags', []))
        art_style_tags = ', '.join(vision_context.get('art_style_tags', []))
        
        # Build entity summaries for batch processing
        entity_summaries = []
        for i, entity in enumerate(entities):
            entity_name = entity.get('name', '')
            entity_type = entity.get('entity_type', '')
            raw_results = entity.get('raw_enrichment_results', {})
            
            # Serialize enrichment data
            spotify_data = json.dumps(raw_results.get('spotify'), indent=2) if raw_results.get('spotify') else "No data found"
            web_search_data = json.dumps(raw_results.get('web_search') or raw_results.get('exa') or raw_results.get('google_cse'), indent=2) if (raw_results.get('web_search') or raw_results.get('exa') or raw_results.get('google_cse')) else "No data found"
            google_places_data = json.dumps(raw_results.get('google_places'), indent=2) if raw_results.get('google_places') else "No data found"
            
            entity_summaries.append({
                'index': i,
                'name': entity_name,
                'type': entity_type,
                'confidence': entity.get('confidence', 0.9),
                'insights': entity.get('insights', ''),
                'spotify_data': spotify_data,
                'web_search_data': web_search_data,
                'google_places_data': google_places_data
            })
        
        # Truncate poster_text and context_document if extremely large
        MAX_POSTER_TEXT_CHARS = 10_000
        MAX_CONTEXT_DOCUMENT_CHARS = 50_000
        
        truncated_poster = (
            poster_text[:MAX_POSTER_TEXT_CHARS] 
            if poster_text and len(poster_text) > MAX_POSTER_TEXT_CHARS 
            else (poster_text or '')
        )
        truncated_context = (
            context_document[:MAX_CONTEXT_DOCUMENT_CHARS] 
            if context_document and len(context_document) > MAX_CONTEXT_DOCUMENT_CHARS 
            else (context_document or '')
        )
        
        # Build batch prompt
        event_title = events[0].get('title', '') if events else ''
        event_desc = events[0].get('description', '') if events else ''
        event_location = events[0].get('location', '') if events else ''
        
        entities_json = json.dumps(entity_summaries, indent=2)
        
        prompt = f"""You are consolidating and screening enrichment data for MULTIPLE entities from an event poster in a SINGLE batch operation.

EVENT CONTEXT:
- Event Title: {event_title}
- Event Description: {event_desc}
- Event Location: {event_location}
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

IMPORTANT: The CONTEXT DOCUMENT above contains authoritative information scraped from URLs provided by the user. This may include artist bios, venue details, and event information that is MORE RELIABLE than web search results for niche/local entities.

ENTITIES WITH RAW ENRICHMENT DATA:
{entities_json}

YOUR TASKS FOR EACH ENTITY:

1. **Relevance Check**: Determine if enrichment results are relevant to the poster context
   - Does the data describe the correct entity type? (e.g., musician vs hair product)
   - Is this the right domain? (music vs chemicals vs products)
   - Does it match the event context? (punk band at punk festival, not hair salon)

2. **Spotify Name Validation**: For entities with Spotify data, validate that the Spotify artist name matches the entity name
   - CRITICAL: Only include Spotify data in filtered_data if the Spotify artist name matches the entity name
   - REJECT Spotify data if artist name doesn't match entity name (e.g., entity "xyz" matched to wrong artist "abc")
   - Use fuzzy matching threshold of 0.75 minimum similarity
   - Exact matches or exact substring matches are preferred
   - If Spotify name doesn't match: Set filtered_data.spotify to null/empty, but keep other valid data (social_media, web_search, etc.)
   - The entity can still be is_relevant=true even if Spotify data is rejected - other enrichment data may be valid

3. **Filter Wrong-Domain Results**:
   - REJECT if data is about wrong domain (e.g., PFAS chemicals instead of PFAS band)
   - REJECT if data is about different entity type (e.g., actress instead of musician)
   - REJECT if confidence is very low or data is generic/vague

4. **Filter Misclassified Items**:
   - REJECT albums, songs, books, artworks misclassified as entities
   - REJECT generic terms (e.g., "concert", "workshop", "event")
   - REJECT items that are part of event title rather than separate entities

5. **Geographic Disambiguation** (CRITICAL):
   - This event takes place in: {event_location}
   - Determine if enrichment data describes THE SAME entity or A DIFFERENT entity:

   ACCEPT if:
   - Entity is traveling/touring TO this location (performer from elsewhere appearing here)
   - No geographic specificity in the data (generic profile, streaming data, social media)
   - Entity operates internationally or across multiple locations

   REJECT if:
   - Data describes a DIFFERENT organization/entity with the same name in an incompatible location
   - Local references (community newspaper, local venue, regional media) pointing to a different region
   - Fixed physical presence (venue, recurring event series) in a different city/country
   - Geographic markers clearly indicate a different location incompatible with the event location

   Key question: "Does this description match an entity that would appear at an event in {event_location}, or is this a completely different entity that happens to share the name?"

   Note: This disambiguation must work for any location, language, or culture. Use geographic markers and context clues, not hardcoded location lists.

6. **Extract Relevant Information**:
   - FIRST check the CONTEXT DOCUMENT for information about this entity - it contains authoritative scraped content
   - If CONTEXT DOCUMENT has biographical info, genre, collaborations, or achievements for this entity, USE IT
   - Then supplement with web search results if they add value
   - Prioritize CONTEXT DOCUMENT over generic/weak web search results

7. **Generate Entity Bio** (event-agnostic):
   - Write 2-3 sentences describing who/what this entity IS (timeless biographical information)
   - PRIORITIZE facts from CONTEXT DOCUMENT (user-provided URLs) over web search results
   - Use specific details: instruments played, musical style, notable collaborations, achievements
   - NEVER reference "this event", "this jam session", "this show", "hosting this", "performing at this"
   - NEVER use filler like "is an entity connected to" or "specific details not provided"
   - Focus on: background, style, notable works, achievements, general expertise
   - If no useful information exists, set is_relevant to false rather than writing vague descriptions

8. **Generate Event Role** (event-specific, optional):
   - Brief phrase describing the entity's role AT THIS SPECIFIC EVENT
   - Examples: "Hosting jam session", "Headlining", "Guest DJ", "Opening act", "Performing on saxophone"
   - Only include if CONTEXT DOCUMENT or POSTER TEXT explicitly mentions a specific role
   - Can be null/empty if no specific role is mentioned (entity is just a performer/participant)
   - Keep it concise (1-2 phrases max)

Return JSON array with one object per entity:
[
  {{
    "index": 0,
    "is_relevant": true/false,
    "confidence": 0.0-1.0,
    "consolidated_description": "2-3 sentence event-agnostic biography (timeless facts about the entity)",
    "event_role": "Brief event-specific role or null if not applicable",
    "key_facts": ["fact1", "fact2", "fact3"],
    "filtered_data": {{
      "spotify": {{
        "url": "https://open.spotify.com/artist/...",
        "uri": "spotify:artist:...",
        "genres": ["genre1", "genre2"],  // Use Spotify genres as-is, don't infer or guess genres
        "followers": 12345,
        "popularity": 85,
        "top_tracks": [],  // Preserve top_tracks array from raw_enrichment_results if available
        "albums": []  // Preserve albums array from raw_enrichment_results if available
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
        "rating": 4.5
      }}
    }},
    "rejection_reason": "why data was rejected (if not relevant)",
    "domain_match": "music|venue|activism|art|wrong_domain"
  }},
  ...
]

CRITICAL: 
- Return ONLY entities that pass validation (is_relevant: true)
- Validate Spotify artist names match entity names strictly - if name doesn't match, exclude Spotify from filtered_data
- If Spotify artist name doesn't match entity name, set filtered_data.spotify to null/empty (don't include it)
- Validate Spotify profiles have meaningful content (at least one track, album, or sufficient followers/popularity)
- If Spotify profile is empty (no tracks, no albums, minimal followers), set filtered_data.spotify to null/empty (don't include it)
- Other enrichment data (social_media, google_cse, google_places) can still be included if valid
- Filter out albums, songs, products misclassified as entities
- Extract actual URLs, Spotify links, social media profiles from raw enrichment data
- Be strict about relevance - better to reject questionable data than show wrong information
- IMPORTANT: An entity can be relevant (is_relevant=true) even if Spotify data is rejected - only exclude Spotify, not the whole entity
"""
        
        try:
            logger.info(f"Batch consolidating {len(entities)} entities (prompt: {len(prompt):,} chars)")
            
            # Call LLM
            response = self.llm.generate_text(
                prompt,
                max_tokens=4096,  # Larger for batch processing
                temperature=0.2  # Low temperature for factual consolidation
            )
            
            # Parse response
            consolidated_entities = self._parse_batch_response(
                response,
                entities,
                vision_context,
                poster_text,
                context_document
            )
            
            # Filter to only relevant entities
            relevant_entities = [
                entity for entity in consolidated_entities 
                if entity.get('is_relevant', False)
            ]
            
            logger.info(
                f"✅ Batch consolidation complete: {len(relevant_entities)}/{len(entities)} entities passed screening"
            )
            
            return relevant_entities
            
        except Exception as e:
            logger.error(f"Batch consolidation failed: {e}", exc_info=True)
            # Fallback to individual consolidation
            return self._batch_fallback(entities, vision_context, poster_text, context_document)
    
    def _parse_batch_response(
        self,
        response: str,
        original_entities: List[Dict[str, Any]],
        vision_context: Dict[str, Any],
        poster_text: str,
        context_document: str
    ) -> List[Dict[str, Any]]:
        """
        Parse LLM batch consolidation response.
        
        @param response: Raw LLM response
        @type response: str
        @param original_entities: Original entities list (for fallback)
        @type original_entities: List[Dict[str, Any]]
        @param vision_context: Vision analysis context (for fallback)
        @type vision_context: Dict[str, Any]
        @param poster_text: OCR text from the poster (for fallback)
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL (for fallback)
        @type context_document: str
        @return: Parsed consolidated entities
        @rtype: List[Dict[str, Any]]
        """
        # Clean response
        cleaned = response.strip()
        
        # Remove markdown code fences
        if cleaned.startswith("```"):
            lines = cleaned.split('\n')
            cleaned = '\n'.join(lines[1:-1]) if len(lines) > 2 else cleaned
        
        try:
            # Extract JSON array
            import re
            json_match = re.search(r'\[.*\]', cleaned, re.DOTALL)
            if json_match:
                consolidated_list = json.loads(json_match.group())
                
                # Map back to original entities by index
                result = []
                for consolidated in consolidated_list:
                    index = consolidated.get('index')
                    if index is not None and 0 <= index < len(original_entities):
                        # Merge consolidated data with original entity
                        original = original_entities[index]
                        merged = {
                            **original,
                            **consolidated
                        }
                        result.append(merged)
                    else:
                        logger.warning(f"Invalid index {index} in batch consolidation response")
                
                return result
            else:
                logger.warning("No JSON array found in batch consolidation response")
                return self._batch_fallback(original_entities, vision_context, poster_text, context_document)
                
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse batch consolidation JSON: {e}")
            return self._batch_fallback(original_entities, vision_context, poster_text, context_document)
    
    def _batch_fallback(
        self,
        entities: List[Dict[str, Any]],
        vision_context: Dict[str, Any],
        poster_text: str,
        context_document: str
    ) -> List[Dict[str, Any]]:
        """
        Fallback to individual consolidation when batch fails.
        
        @param entities: Entities to consolidate
        @type entities: List[Dict[str, Any]]
        @param vision_context: Vision context
        @type vision_context: Dict[str, Any]
        @param poster_text: Poster text
        @type poster_text: str
        @param context_document: Context document
        @type context_document: str
        @return: Consolidated entities
        @rtype: List[Dict[str, Any]]
        """
        logger.warning("Falling back to individual consolidation")
        results = []
        for entity in entities:
            consolidated = self.consolidate_enrichment(
                entity_name=entity.get('name', ''),
                entity_type=entity.get('entity_type', ''),
                entity_confidence=entity.get('confidence', 0.9),
                _entity_insights=entity.get('insights', ''),
                vision_context=vision_context,
                raw_enrichment_results=entity.get('raw_enrichment_results', {}),
                poster_text=poster_text,
                context_document=context_document
            )
            if consolidated.get('is_relevant', False):
                merged = {**entity, **consolidated}
                results.append(merged)
        return results
    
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

