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
from typing import Any, TypeAlias

from apps.enrichment.config import CONSOLIDATION_TEMPERATURE
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.enrichment.response_parser import ResponseParseError, ResponseParser
from apps.enrichment.utils.json_utils import (
    MAX_CONTEXT_DOCUMENT_CHARS,
    MAX_POSTER_TEXT_CHARS,
)
from apps.enrichment.utils.prompt_builder import (
    EnrichmentData,
    PromptBuilder,
    TruncatedContent,
    VisionContext,
)

logger = logging.getLogger(__name__)

JsonValue: TypeAlias = Any
JsonObject: TypeAlias = dict[str, JsonValue]
JsonObjectList: TypeAlias = list[JsonObject]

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

    def __init__(
        self,
        openrouter_client: OpenRouterClient | None = None,
        response_parser: ResponseParser | None = None,
    ):
        """
        Initialize enrichment consolidator.

        @param openrouter_client: OpenRouter client for LLM calls
        @type openrouter_client: Optional[OpenRouterClient]
        @param response_parser: Response parser for LLM outputs (injectable for DIP compliance)
        @type response_parser: Optional[ResponseParser]
        """
        self.llm: OpenRouterClient = openrouter_client or OpenRouterClient()
        self.response_parser: ResponseParser = response_parser or ResponseParser()
        logger.info("Enrichment consolidator initialized")

    async def consolidate_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        entity_confidence: float,
        vision_context: JsonObject,
        raw_enrichment_results: JsonObject,
        poster_text: str = "",
        context_document: str = "",
    ) -> JsonObject:
        """
        Use strategy-specific prompts and LLM to consolidate and filter enrichment results.

        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param entity_confidence: Entity detection confidence
        @type entity_confidence: float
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
        # Extract structured context using PromptBuilder utilities
        ctx = VisionContext.from_dict(vision_context)
        enrichment_data = EnrichmentData.from_dict(raw_enrichment_results)
        content = TruncatedContent.from_raw(poster_text, context_document)

        logger.info(
            f"Consolidating {entity_name} ({entity_type}) for event type '{ctx.event_type}'"
        )

        self._log_truncation_warnings(entity_name, poster_text, context_document)

        # Build prompt
        prompt = self._build_single_entity_prompt(
            ctx, content, entity_name, entity_type, entity_confidence, enrichment_data
        )

        try:
            # Call LLM and parse response
            consolidated = await self._call_llm_and_parse(
                prompt,
                entity_name,
                raw_enrichment_results,
            )
            self._log_consolidation_result(entity_name, consolidated)
            return consolidated

        except Exception as e:
            logger.error(f"Consolidation failed for {entity_name}: {e}")
            return self._error_fallback(entity_name, raw_enrichment_results, str(e))

    def _log_truncation_warnings(
        self, entity_name: str, poster_text: str, context_document: str
    ) -> None:
        """
        Log warnings when content is truncated.

        @param entity_name: Entity name for logging
        @type entity_name: str
        @param poster_text: Original poster text
        @type poster_text: str
        @param context_document: Original context document
        @type context_document: str
        """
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

    def _build_single_entity_prompt(
        self,
        ctx: VisionContext,
        content: TruncatedContent,
        entity_name: str,
        entity_type: str,
        entity_confidence: float,
        enrichment_data: EnrichmentData,
    ) -> str:
        """
        Build prompt for single entity consolidation.

        @param ctx: Vision context
        @type ctx: VisionContext
        @param content: Truncated content
        @type content: TruncatedContent
        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param entity_confidence: Entity confidence score
        @type entity_confidence: float
        @param enrichment_data: Enrichment data from providers
        @type enrichment_data: EnrichmentData
        @return: Complete prompt string
        @rtype: str
        """
        vision_section = PromptBuilder.build_vision_context_section(ctx)
        content_sections = PromptBuilder.build_content_sections(content)
        entity_section = PromptBuilder.build_entity_section(
            entity_name, entity_type, entity_confidence
        )
        enrichment_section = PromptBuilder.build_enrichment_section(enrichment_data)

        return f"""{CONSOLIDATION_PROMPT}

{vision_section}

{content_sections}

{entity_section}

{enrichment_section}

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

    async def _call_llm_and_parse(
        self, prompt: str, entity_name: str, raw_results: JsonObject
    ) -> JsonObject:
        """
        Call LLM with prompt and parse the response.

        @param prompt: The prompt to send to LLM
        @type prompt: str
        @param entity_name: Entity name for logging
        @type entity_name: str
        @param raw_results: Raw enrichment results for fallback
        @type raw_results: JsonObject
        @return: Parsed consolidation result
        @rtype: JsonObject
        """
        prompt_length = len(prompt)
        max_prompt_chars = 500_000  # ~125K tokens, well under 1M token limit

        if prompt_length > max_prompt_chars:
            logger.warning(
                f"Prompt exceeds {max_prompt_chars:,} chars ({prompt_length:,} chars, "
                f"~{prompt_length // 4:,} tokens) for entity {entity_name}. "
                f"This is still within model limits but may impact cost."
            )

        logger.info(
            f"Consolidating enrichment for: {entity_name} (prompt: {prompt_length:,} chars, ~{prompt_length // 4:,} tokens)"
        )

        response = await self.llm.generate_text_async(
            prompt,
            temperature=CONSOLIDATION_TEMPERATURE,
        )

        return self._parse_consolidation_response(response, entity_name, raw_results)

    def _log_consolidation_result(self, entity_name: str, consolidated: JsonObject) -> None:
        """
        Log the result of consolidation.

        @param entity_name: Entity name
        @type entity_name: str
        @param consolidated: Consolidation result
        @type consolidated: JsonObject
        """
        if consolidated.get("is_relevant"):
            logger.info(
                f"✅ Accepted enrichment for {entity_name}: "
                f"{consolidated.get('domain_match')} (confidence={consolidated.get('confidence', 0):.2f})"
            )
        else:
            logger.warning(
                f"❌ Rejected enrichment for {entity_name}: "
                f"{consolidated.get('rejection_reason', 'Unknown reason')}"
            )

    def _parse_consolidation_response(
        self, response: str, entity_name: str, raw_results: JsonObject
    ) -> JsonObject:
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
        try:
            return self.response_parser.parse_consolidation_response(response, entity_name)
        except ResponseParseError as e:
            logger.warning(f"Failed to parse consolidation for {entity_name}: {e}")
            return self._error_fallback(entity_name, raw_results, str(e))

    async def consolidate_and_screen_batch(
        self,
        entities: JsonObjectList,
        vision_context: JsonObject,
        events: JsonObjectList,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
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

        ctx = VisionContext.from_dict(vision_context)
        content = TruncatedContent.from_raw(poster_text, context_document)

        logger.info(
            f"Batch consolidating {len(entities)} entities for event type '{ctx.event_type}'"
        )

        # Build batch prompt
        prompt = self._build_batch_prompt(entities, ctx, content, events)

        try:
            # Call LLM and process response
            return await self._call_batch_llm_and_filter(
                prompt,
                entities,
                vision_context,
                poster_text,
                context_document,
            )

        except Exception as e:
            logger.error(f"Batch consolidation failed: {e}", exc_info=True)
            return await self._batch_fallback(
                entities,
                vision_context,
                poster_text,
                context_document,
            )

    def _build_entity_summaries(self, entities: JsonObjectList) -> JsonObjectList:
        """
        Build entity summaries for batch processing.

        @param entities: List of entities with raw enrichment data
        @type entities: JsonObjectList
        @return: List of entity summary dicts
        @rtype: JsonObjectList
        """
        summaries: list[dict[str, object]] = []
        for i, entity in enumerate(entities):
            raw_results_value = entity.get("raw_enrichment_results")
            if isinstance(raw_results_value, dict):
                raw_results: dict[str, object] = raw_results_value
            else:
                raw_results = {}
            enrichment_data = EnrichmentData.from_dict(raw_results)

            summaries.append(
                {
                    "index": i,
                    "name": entity.get("name", ""),
                    "type": entity.get("entity_type", ""),
                    "confidence": entity.get("confidence", 0.9),
                    "insights": entity.get("insights", ""),
                    "spotify_data": enrichment_data.spotify,
                    "web_search_data": enrichment_data.web_search,
                    "google_places_data": enrichment_data.google_places,
                }
            )
        return summaries

    def _build_batch_prompt(
        self,
        entities: JsonObjectList,
        ctx: VisionContext,
        content: TruncatedContent,
        events: JsonObjectList,
    ) -> str:
        """
        Build prompt for batch entity consolidation.

        @param entities: List of entities with raw enrichment data
        @type entities: JsonObjectList
        @param ctx: Vision context
        @type ctx: VisionContext
        @param content: Truncated content
        @type content: TruncatedContent
        @param events: List of events extracted from poster
        @type events: JsonObjectList
        @return: Complete batch prompt string
        @rtype: str
        """
        entity_summaries = self._build_entity_summaries(entities)

        event_title = events[0].get("title", "") if events else ""
        event_desc = events[0].get("description", "") if events else ""
        event_location = events[0].get("location", "") if events else ""

        entities_json = json.dumps(entity_summaries, indent=2)
        content_sections = PromptBuilder.build_content_sections(content)

        return f"""You are consolidating and screening enrichment data for MULTIPLE entities from an event poster in a SINGLE batch operation.

EVENT CONTEXT:
- Event Title: {event_title}
- Event Description: {event_desc}
- Event Location: {event_location}
- Overall Theme: {ctx.overall_theme}
- Event Type: {ctx.event_type}
- Atmosphere: {ctx.atmosphere}
- Genre Hints: {ctx.genre_hints}
- Movement Tags: {ctx.movement_tags}
- Art Style Tags: {ctx.art_style_tags}

{content_sections}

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

    async def _call_batch_llm_and_filter(
        self,
        prompt: str,
        entities: JsonObjectList,
        vision_context: JsonObject,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
        """
        Call LLM for batch consolidation and filter to relevant entities.

        @param prompt: The batch prompt
        @type prompt: str
        @param entities: Original entities list
        @type entities: JsonObjectList
        @param vision_context: Vision context for fallback
        @type vision_context: JsonObject
        @param poster_text: Poster text for fallback
        @type poster_text: str
        @param context_document: Context document for fallback
        @type context_document: str
        @return: List of relevant consolidated entities
        @rtype: JsonObjectList
        """
        logger.info(f"Batch consolidating {len(entities)} entities (prompt: {len(prompt):,} chars)")

        response = await self.llm.generate_text_async(
            prompt,
            temperature=CONSOLIDATION_TEMPERATURE,
        )

        consolidated_entities = await self._parse_batch_response(
            response,
            entities,
            vision_context,
            poster_text,
            context_document,
        )

        relevant_entities = [
            entity for entity in consolidated_entities if entity.get("is_relevant", False)
        ]

        logger.info(
            f"✅ Batch consolidation complete: {len(relevant_entities)}/{len(entities)} entities passed screening"
        )

        return relevant_entities

    async def _parse_batch_response(
        self,
        response: str,
        original_entities: JsonObjectList,
        vision_context: JsonObject,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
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
        try:
            return self.response_parser.parse_batch_consolidation_response(
                response, original_entities
            )
        except ResponseParseError as e:
            logger.warning(f"Failed to parse batch consolidation: {e}")
            return await self._batch_fallback(
                original_entities,
                vision_context,
                poster_text,
                context_document,
            )

    async def _batch_fallback(
        self,
        entities: JsonObjectList,
        vision_context: JsonObject,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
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
        results: list[dict[str, object]] = []
        for entity in entities:
            name_value = entity.get("name")
            entity_name = name_value if isinstance(name_value, str) else ""
            type_value = entity.get("entity_type")
            entity_type = type_value if isinstance(type_value, str) else ""
            confidence_value = entity.get("confidence")
            entity_confidence = (
                float(confidence_value) if isinstance(confidence_value, (int, float)) else 0.9
            )
            raw_results_value = entity.get("raw_enrichment_results")
            raw_enrichment_results = (
                raw_results_value if isinstance(raw_results_value, dict) else {}
            )

            consolidated = await self.consolidate_enrichment(
                entity_name=entity_name,
                entity_type=entity_type,
                entity_confidence=entity_confidence,
                vision_context=vision_context,
                raw_enrichment_results=raw_enrichment_results,
                poster_text=poster_text,
                context_document=context_document,
            )
            if consolidated.get("is_relevant", False):
                merged: dict[str, object] = {**dict(entity), **dict(consolidated)}
                results.append(merged)
        return results

    def _error_fallback(
        self, _entity_name: str, _raw_results: JsonObject, error_msg: str
    ) -> JsonObject:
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
            "domain_match": "error",
        }
