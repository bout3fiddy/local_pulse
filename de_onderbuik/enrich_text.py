"""
Text Enrichment Utility - Entity Extraction and Context Enrichment

Purpose:
    Standalone utility for taking raw extracted text (e.g., from poster OCR) and
    enriching it with comprehensive information from multiple sources. Extracts
    entities, venues, and events, then gathers detailed information to create
    context-rich aggregated text suitable for downstream processing.

Critical Components:
    - TextEnricher: Main class orchestrating multi-source enrichment
    - enrich_text(): Primary method for comprehensive text enrichment
    - Entity extraction using OpenRouter for intelligent parsing
    - Google Knowledge Graph enrichment for entity details
    - Google Places enrichment for venue and location information
    - Tavily web search for additional context and current information

Navigation Guide:
    1. Start with TextEnricher.enrich_text() for main functionality
    2. Entity extraction in _extract_entities_from_text()
    3. Knowledge Graph enrichment in _enrich_with_knowledge_graph()
    4. Places enrichment in _enrich_with_places()
    5. Web search enrichment in _enrich_with_web_search()
    6. Aggregation logic in _aggregate_enrichment_data()

Design Decisions:
    - Multi-source enrichment strategy for maximum information coverage
    - OpenRouter for intelligent entity extraction from unstructured text
    - Parallel enrichment from Google KG, Places, and Tavily APIs
    - Comprehensive aggregation preserving all available information
    - Memory-efficient processing with configurable limits
    - Atomic operation with clear error handling

Dependencies:
    - Used by: Event analysis pipelines, entity enrichment workflows
    - Depends on: OpenRouter, Google KG, Google Places, Tavily extractors
    - External: Multiple APIs (OpenRouter, Google KG, Google Places, Tavily)

Example Usage:
    from de_onderbuik.enrich_text import TextEnricher
    
    enricher = TextEnricher()
    raw_text = "LOOSE ENDS\\nTHE BUG CLUB\\nSATURDAY 23 AUGUST\\nBETON-T UTRECHT"
    enriched = enricher.enrich_text(raw_text)
    print(enriched)

Performance Notes:
    - Entity extraction: 2-5 seconds depending on text complexity
    - Multi-source enrichment: 5-15 seconds total (parallel requests)
    - Memory usage: ~20-100MB depending on enrichment data volume
    - Configurable timeouts and result limits for performance tuning
"""

import os
import logging
import re
from typing import Dict, List, Optional, Any, Set
from datetime import datetime
from dotenv import load_dotenv

from de_onderbuik.openrouter import OpenRouterClient, OpenRouterAPIError
from de_onderbuik.google_kg_extractor import GoogleKGExtractor, APIKeyMissingError as KGAPIKeyMissingError
from de_onderbuik.google_places_extractor import GooglePlacesExtractor, APIKeyMissingError as PlacesAPIKeyMissingError
from de_onderbuik.tavily_extractor import TavilyExtractor, TavilyConfigurationError, TavilyAPIError
from de_onderbuik.rich_utils import setup_rich_logging, print_panel, print_success, print_error, progress_context
from de_onderbuik.cost_calculator import get_global_cost_tracker, format_cost_summary

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_MAX_ENTITIES = 10
DEFAULT_MAX_PLACES = 5
DEFAULT_MAX_WEB_RESULTS = 3

# URL extraction patterns
URL_PATTERNS = [
    r'https?://[^\s\n\r]+',  # Standard HTTP/HTTPS URLs
    r'www\.[^\s\n\r]+\.[a-z]{2,}',  # www.domain.com format
    r'[a-zA-Z0-9-]+\.[a-z]{2,}(?:/[^\s]*)?',  # domain.com format
]
ENTITY_EXTRACTION_PROMPT = """
Analyze this text extracted from a poster and identify all meaningful entities.

Extract each distinct name, term, or item that could be:
- Performer/artist/band names (keep complete names together)
- Venue/location names  
- Event/festival names
- Dates, times, prices, websites

IMPORTANT: Combine multi-word names that belong together.
Examples: "LOOSE ENDS" = one entity, "FEMME FUGAZI" = one entity, "THE BUG CLUB" = one entity

List each entity on a separate line in this format:
ENTITY: entity_name

Text to analyze:
{text}
"""

BATCH_QUERY_GENERATION_PROMPT = """
Generate optimized search queries for ALL entities. Each query must be MAXIMUM 5 words.

Entities: {entity_list}

For each entity, provide exactly 3 queries in this format:

ENTITY: entity_name
KG: [max 5 words for knowledge graph]
PLACES: [max 5 words for places search]
WEB: [max 5 words for web search]

Example:
ENTITY: the bug club
KG: the bug club band
PLACES: the bug club venue
WEB: the bug club tour

Generate for all entities now:
"""

FILTERING_PROMPT = """
You have enrichment data for an event poster. Analyze each piece of information and determine if it's relevant.

Context: Event poster (could be music, theater, art, comedy, conference, etc.)

For each entity and its enrichment data, decide what to keep:
RELEVANT = Performers, artists, entertainers, event venues, cultural spaces, event organizers, event-related businesses
IRRELEVANT = Random businesses unrelated to events, residential addresses, completely unrelated entities

Original poster text: {original_text}

For each entity, list what information is RELEVANT and should be kept:

Entity: [entity_name]
- Keep: [list relevant information]
- Remove: [list irrelevant information]

Focus on event/entertainment context.
"""

EVENT_ENTITY_EXTRACTION_PROMPT = """
Analyze this website content from an event page and extract all relevant event entities.

Focus on identifying:
- Performing artists/bands/DJs (the actual performers, not the event name)
- Supporting acts, opening acts
- Headliners vs supporting performers
- Event organizers/promoters
- Venue/location details
- Event dates and times

IMPORTANT: Distinguish between:
- Event names (e.g., "Loose Ends Festival") vs actual performers
- Venue names vs performer names
- Organizer names vs performer names

Website content:
{website_content}

List each performing entity on a separate line:
PERFORMER: [artist/band name]
VENUE: [venue name]
ORGANIZER: [organizer name if different from venue]
EVENT: [event name if different from performer names]
"""

LOCATION_EXTRACTION_PROMPT = """
Extract location information from this text.

Look for:
- Venue names
- Street addresses
- City names
- Neighborhood/area names
- Postal codes
- Country names

Text: {text}

List each location element:
VENUE: [venue name]
ADDRESS: [street address]
CITY: [city name]
AREA: [neighborhood/area]
COUNTRY: [country]
"""


class TextEnrichmentError(Exception):
    """Base exception for text enrichment related errors."""
    pass


class EntityExtractionError(TextEnrichmentError):
    """Raised when entity extraction fails."""
    pass


class EnrichmentAggregationError(TextEnrichmentError):
    """Raised when enrichment data aggregation fails."""
    pass


class QueryGenerationAgent:
    """
    Batch query generation agent for optimized search queries.
    
    Generates all queries at once for maximum efficiency and consistency.
    """
    
    def __init__(self, openrouter_client: OpenRouterClient):
        """
        Initialize query generation agent.
        
        @param openrouter_client: OpenRouter client for query generation
        """
        self.openrouter_client = openrouter_client
        logger.info("Query generation agent initialized")
    
    def generate_all_queries(self, entities: List[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
        """
        Generate optimized search queries for all entities at once.
        
        @param entities: List of all entities
        @return: Dictionary mapping entity names to their query sets
        """
        entity_names = [entity['name'] for entity in entities]
        entity_list = ', '.join(entity_names)
        
        prompt = BATCH_QUERY_GENERATION_PROMPT.format(entity_list=entity_list)
        
        response = self.openrouter_client.generate_text(
            prompt,
            max_tokens=2048,
            temperature=0.1
        )
        
        # Parse batch response
        all_queries = {}
        lines = response.split('\n')
        current_entity = None
        
        for line in lines:
            line = line.strip()
            if line.startswith('ENTITY:'):
                current_entity = line.replace('ENTITY:', '').strip()
                all_queries[current_entity] = {}
            elif current_entity and line.startswith('KG:'):
                query = line.replace('KG:', '').strip()
                if len(query.split()) > 5:
                    raise ValueError(f"KG query too long for {current_entity}: {query}")
                all_queries[current_entity]['knowledge_graph_query'] = query
            elif current_entity and line.startswith('PLACES:'):
                query = line.replace('PLACES:', '').strip()
                if len(query.split()) > 5:
                    raise ValueError(f"Places query too long for {current_entity}: {query}")
                all_queries[current_entity]['places_query'] = query
            elif current_entity and line.startswith('WEB:'):
                query = line.replace('WEB:', '').strip()
                if len(query.split()) > 5:
                    raise ValueError(f"Web query too long for {current_entity}: {query}")
                all_queries[current_entity]['web_search_query'] = query
        
        # Validate all entities have complete query sets
        for entity_name in entity_names:
            if entity_name not in all_queries:
                raise ValueError(f"No queries generated for entity: {entity_name}")
            if len(all_queries[entity_name]) != 3:
                raise ValueError(f"Incomplete queries for {entity_name}: {list(all_queries[entity_name].keys())}")
        
        logger.info(f"Generated complete query sets for {len(all_queries)} entities")
        return all_queries


class FilteringAgent:
    """
    Intelligent filtering and curation agent.
    
    Analyzes enrichment data, determines relevance, removes irrelevant information,
    while preserving ALL relevant data in the original structure.
    """
    
    def __init__(self, openrouter_client: OpenRouterClient):
        """
        Initialize filtering agent.
        
        @param openrouter_client: OpenRouter client for filtering
        """
        self.openrouter_client = openrouter_client
        logger.info("Filtering agent initialized")
    
    def filter_enrichment_data(
        self, 
        original_text: str, 
        enrichment_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Filter enrichment data to remove clearly irrelevant information.
        
        @param original_text: Original poster text
        @param enrichment_data: All enrichment data from various sources
        @return: Filtered enrichment data with irrelevant entries removed
        """
        filtered_data = {}
        
        # Filter Knowledge Graph results
        kg_data = enrichment_data.get('knowledge_graph', {})
        filtered_kg = {}
        for entity_name, data in kg_data.items():
            top_result = data.get('top_result', {})
            if top_result:
                # Keep if it's event/entertainment-related
                types = top_result.get('types', [])
                description = top_result.get('description', '').lower()
                
                is_event_related = (
                    any(event_type in types for event_type in ['MusicGroup', 'Person', 'Organization', 'Place', 'Event', 'CreativeWork']) or
                    any(event_word in description for event_word in ['band', 'music', 'artist', 'performer', 'venue', 'theater', 'event', 'festival', 'show', 'concert'])
                )
                
                if is_event_related or len(types) == 0:  # Keep if no clear type info
                    filtered_kg[entity_name] = data
                    logger.info(f"Kept KG data for {entity_name}: event-related")
                else:
                    logger.info(f"Filtered out KG data for {entity_name}: not event-related ({types})")
        
        filtered_data['knowledge_graph'] = filtered_kg
        
        # Filter Places results
        places_data = enrichment_data.get('places', {})
        filtered_places = {}
        for entity_name, data in places_data.items():
            places_results = data.get('places_results', [])
            if places_results:
                # Keep venues that might be music-related
                top_place = places_results[0]
                types = top_place.get('types', [])
                name = top_place.get('name', '').lower()
                
                # Remove clearly non-event venues
                is_irrelevant = any(bad_type in ' '.join(types).lower() for bad_type in [
                    'restaurant', 'food', 'meal', 'grocery', 'store', 'shop', 'office', 'bank', 'hospital', 'residential'
                ])
                
                if not is_irrelevant:
                    filtered_places[entity_name] = data
                    logger.info(f"Kept Places data for {entity_name}")
                else:
                    logger.info(f"Filtered out Places data for {entity_name}: non-event venue")
        
        filtered_data['places'] = filtered_places
        
        # Keep all web search results (they're usually more relevant)
        filtered_data['web_search'] = enrichment_data.get('web_search', {})
        
        logger.info("Successfully filtered enrichment data using rule-based approach")
        return filtered_data
    
    def _basic_aggregation(self, original_text: str, enrichment_data: Dict[str, Any]) -> str:
        """
        Basic fallback aggregation without AI curation.
        
        @param original_text: Original text
        @param enrichment_data: Enrichment data
        @return: Basic aggregated text
        """
        sections = [
            "=== ORIGINAL TEXT ===",
            original_text,
            "",
            "=== ENRICHMENT SUMMARY ===",
            f"Knowledge Graph results: {len(enrichment_data.get('knowledge_graph', {}))}",
            f"Places results: {len(enrichment_data.get('places', {}))}",
            f"Web search results: {len(enrichment_data.get('web_search', {}))}",
            f"Timestamp: {datetime.now().isoformat()}"
        ]
        
        return "\n".join(sections)


class TextEnricher:
    """
    Text enrichment processor using multiple information sources.
    
    Handles entity extraction from raw text and enrichment using Google KG,
    Google Places, and Tavily APIs to create comprehensive context-rich text.
    """
    
    def __init__(
        self,
        openrouter_api_key: Optional[str] = None,
        openrouter_model: Optional[str] = None,
        google_kg_api_key: Optional[str] = None,
        google_places_api_key: Optional[str] = None,
        tavily_api_key: Optional[str] = None,
        timeout: float = 30.0
    ):
        """
        Initialize text enricher with API configurations.
        
        @param openrouter_api_key: OpenRouter API key
        @type openrouter_api_key: Optional[str]
        @param openrouter_model: OpenRouter model name
        @type openrouter_model: Optional[str]
        @param google_kg_api_key: Google Knowledge Graph API key
        @type google_kg_api_key: Optional[str]
        @param google_places_api_key: Google Places API key
        @type google_places_api_key: Optional[str]
        @param tavily_api_key: Tavily API key
        @type tavily_api_key: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        """
        # Initialize OpenRouter for entity extraction
        try:
            self.openrouter_client = OpenRouterClient(
                api_key=openrouter_api_key,
                model=openrouter_model,
                timeout=timeout
            )
        except Exception as e:
            logger.error(f"Failed to initialize OpenRouter client: {e}")
            self.openrouter_client = None
        
        # Initialize Google Knowledge Graph extractor
        try:
            self.kg_extractor = GoogleKGExtractor(
                api_key=google_kg_api_key,
                timeout=timeout
            )
        except KGAPIKeyMissingError as e:
            logger.warning(f"Google KG extractor not available: {e}")
            self.kg_extractor = None
        
        # Initialize Google Places extractor
        try:
            self.places_extractor = GooglePlacesExtractor(
                api_key=google_places_api_key,
                timeout=timeout
            )
        except PlacesAPIKeyMissingError as e:
            logger.warning(f"Google Places extractor not available: {e}")
            self.places_extractor = None
        
        # Initialize Tavily extractor
        try:
            self.tavily_extractor = TavilyExtractor(api_key=tavily_api_key)
        except TavilyConfigurationError as e:
            logger.warning(f"Tavily extractor not available: {e}")
            self.tavily_extractor = None
        
        self.timeout = timeout
        
        # Initialize intelligent agents
        if self.openrouter_client:
            self.query_agent = QueryGenerationAgent(self.openrouter_client)
            self.filtering_agent = FilteringAgent(self.openrouter_client)
        else:
            self.query_agent = None
            self.filtering_agent = None
        
        logger.info("Text enricher initialized with available extractors and agents")
    
    def _extract_urls_from_text(self, text: str) -> List[str]:
        """
        Extract URLs from text using multiple patterns.
        
        @param text: Text to search for URLs
        @return: List of found URLs (normalized)
        """
        urls = []
        text_lower = text.lower()
        
        for pattern in URL_PATTERNS:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                # Normalize URL
                url = match.strip()
                if not url.startswith('http'):
                    if url.startswith('www.'):
                        url = 'https://' + url
                    else:
                        url = 'https://' + url
                
                # Remove trailing punctuation
                url = url.rstrip('.,;:!?')
                
                if url not in urls and len(url) > 8:  # Basic validation
                    urls.append(url)
        
        logger.info(f"Extracted {len(urls)} URLs from text: {urls}")
        return urls
    
    def _extract_location_from_text(self, text: str) -> Dict[str, str]:
        """
        Extract location information from text using OpenRouter.
        
        @param text: Text to analyze for location information
        @return: Dictionary of location elements
        """
        if not self.openrouter_client:
            return {}
        
        prompt = LOCATION_EXTRACTION_PROMPT.format(text=text)
        response = self.openrouter_client.generate_text(
            prompt, 
            max_tokens=1024, 
            temperature=0.1
        )
        
        # Parse location information
        location_info = {}
        lines = response.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('VENUE:'):
                location_info['venue'] = line.replace('VENUE:', '').strip()
            elif line.startswith('ADDRESS:'):
                location_info['address'] = line.replace('ADDRESS:', '').strip()
            elif line.startswith('CITY:'):
                location_info['city'] = line.replace('CITY:', '').strip()
            elif line.startswith('AREA:'):
                location_info['area'] = line.replace('AREA:', '').strip()
            elif line.startswith('COUNTRY:'):
                location_info['country'] = line.replace('COUNTRY:', '').strip()
        
        return location_info
    
    def _extract_entities_from_website_content(self, website_content: str) -> List[Dict[str, Any]]:
        """
        Extract event entities from crawled website content.
        
        @param website_content: Content from event website
        @return: List of extracted event entities
        """
        if not self.openrouter_client:
            return []
        
        prompt = EVENT_ENTITY_EXTRACTION_PROMPT.format(website_content=website_content)
        response = self.openrouter_client.generate_text(
            prompt, 
            max_tokens=2048, 
            temperature=0.1
        )
        
        # Parse entities
        entities = []
        lines = response.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('PERFORMER:'):
                name = line.replace('PERFORMER:', '').strip()
                if name:
                    entities.append({
                        "name": name,
                        "type": "performer",
                        "context": "extracted from event website"
                    })
            elif line.startswith('VENUE:'):
                name = line.replace('VENUE:', '').strip()
                if name:
                    entities.append({
                        "name": name,
                        "type": "venue",
                        "context": "extracted from event website"
                    })
            elif line.startswith('ORGANIZER:'):
                name = line.replace('ORGANIZER:', '').strip()
                if name:
                    entities.append({
                        "name": name,
                        "type": "organizer",
                        "context": "extracted from event website"
                    })
            elif line.startswith('EVENT:'):
                name = line.replace('EVENT:', '').strip()
                if name:
                    entities.append({
                        "name": name,
                        "type": "event",
                        "context": "extracted from event website"
                    })
        
        logger.info(f"Extracted {len(entities)} entities from website content")
        return entities

    def enrich_text(
        self,
        raw_text: str,
        max_entities: int = DEFAULT_MAX_ENTITIES,
        max_places: int = DEFAULT_MAX_PLACES,
        max_web_results: int = DEFAULT_MAX_WEB_RESULTS,
        display_progress: bool = False
    ) -> str:
        """
        Enrich raw text using URL-first strategy for maximum event context.
        
        NEW STRATEGY:
        1. Extract URLs from poster text and crawl for detailed event info
        2. Extract location information and enrich with Google Places
        3. Extract actual performing entities from crawled content
        4. Enrich only the most relevant entities (performers + venue)
        
        @param raw_text: Raw text extracted from poster/source
        @type raw_text: str
        @param max_entities: Maximum entities to extract and enrich
        @type max_entities: int
        @param max_places: Maximum places to search and enrich
        @type max_places: int
        @param max_web_results: Maximum web search results per entity
        @type max_web_results: int
        @param display_progress: Whether to show progress indicators
        @type display_progress: bool
        @return: Enriched text with comprehensive event context
        @rtype: str
        @raises: TextEnrichmentError if enrichment fails
        """
        if not raw_text or not raw_text.strip():
            logger.warning("Empty text provided for enrichment")
            return ""
        
        if display_progress:
            print_panel(f"🎯 URL-First Event Enrichment: {len(raw_text)} characters", style="bold blue")
        
        try:
            enrichment_data = {}
            all_entities = []
            
            # STEP 1: Extract and crawl URLs for detailed event information
            if display_progress:
                with progress_context("🔗 Extracting and crawling URLs...") as (progress, task):
                    urls = self._extract_urls_from_text(raw_text)
                    website_content = ""
                    if urls and self.tavily_extractor:
                        try:
                            url_results = self.tavily_extractor.extract_url_content(
                                urls[:3],  # Limit to first 3 URLs
                                extract_depth="advanced",
                                format_type="markdown"
                            )
                            for result in url_results.get("results", []):
                                website_content += result.get("raw_content", "") + "\n\n"
                            enrichment_data['website_content'] = {
                                'urls_found': urls,
                                'content_extracted': len(website_content) > 0,
                                'content_length': len(website_content),
                                'raw_content': website_content[:5000]  # Store first 5k chars
                            }
                        except TavilyAPIError as e:
                            logger.warning(f"URL extraction failed: {e}")
                            website_content = ""
                    
                    if progress and task:
                        progress.update(task, description=f"✅ Crawled {len(urls)} URLs, got {len(website_content)} chars")
            else:
                urls = self._extract_urls_from_text(raw_text)
                website_content = ""
                if urls and self.tavily_extractor:
                    try:
                        url_results = self.tavily_extractor.extract_url_content(
                            urls[:3], extract_depth="advanced", format_type="markdown"
                        )
                        for result in url_results.get("results", []):
                            website_content += result.get("raw_content", "") + "\n\n"
                    except TavilyAPIError as e:
                        logger.warning(f"URL extraction failed: {e}")
            
            # STEP 2: Extract location information and enrich with Places
            if display_progress:
                with progress_context("📍 Extracting location information...") as (progress, task):
                    location_info = self._extract_location_from_text(raw_text + " " + website_content)
                    places_data = {}
                    if location_info and self.places_extractor:
                        # Search for venue using location information
                        search_terms = []
                        if location_info.get('venue'):
                            search_terms.append(location_info['venue'])
                        if location_info.get('city'):
                            search_terms.append(f"{location_info.get('venue', '')} {location_info['city']}".strip())
                        
                        for search_term in search_terms[:2]:  # Limit searches
                            if search_term:
                                places = self.places_extractor.search_places(search_term, max_results=3)
                                if places:
                                    places_data[search_term] = {
                                        'places_results': places,
                                        'top_result': places[0]
                                    }
                    
                    enrichment_data['location'] = location_info
                    enrichment_data['places'] = places_data
                    if progress and task:
                        progress.update(task, description=f"✅ Found location: {location_info.get('city', 'N/A')}")
            else:
                location_info = self._extract_location_from_text(raw_text + " " + website_content)
                places_data = {}
                if location_info and self.places_extractor:
                    search_terms = []
                    if location_info.get('venue'):
                        search_terms.append(location_info['venue'])
                    if location_info.get('city'):
                        search_terms.append(f"{location_info.get('venue', '')} {location_info['city']}".strip())
                    
                    for search_term in search_terms[:2]:
                        if search_term:
                            places = self.places_extractor.search_places(search_term, max_results=3)
                            if places:
                                places_data[search_term] = {
                                    'places_results': places,
                                    'top_result': places[0]
                                }
                
                enrichment_data['location'] = location_info
                enrichment_data['places'] = places_data
            
            # STEP 3: Extract actual performing entities from website content
            if display_progress:
                with progress_context("🎭 Extracting event entities...") as (progress, task):
                    if website_content:
                        website_entities = self._extract_entities_from_website_content(website_content)
                        all_entities.extend(website_entities)
                    
                    # Also extract basic entities from poster text as fallback
                    poster_entities = self._extract_entities_from_text(raw_text)
                    all_entities.extend(poster_entities)
                    
                    # Prioritize performers and venues
                    priority_entities = []
                    for entity in all_entities:
                        if entity['type'] in ['performer', 'venue', 'organizer']:
                            priority_entities.append(entity)
                    
                    # Add other entities if we don't have enough
                    other_entities = [e for e in all_entities if e not in priority_entities]
                    target_entities = (priority_entities + other_entities)[:max_entities]
                    
                    if progress and task:
                        progress.update(task, description=f"✅ Found {len(target_entities)} priority entities")
            else:
                if website_content:
                    website_entities = self._extract_entities_from_website_content(website_content)
                    all_entities.extend(website_entities)
                
                poster_entities = self._extract_entities_from_text(raw_text)
                all_entities.extend(poster_entities)
                
                priority_entities = []
                for entity in all_entities:
                    if entity['type'] in ['performer', 'venue', 'organizer']:
                        priority_entities.append(entity)
                
                other_entities = [e for e in all_entities if e not in priority_entities]
                target_entities = (priority_entities + other_entities)[:max_entities]
            
            # STEP 4: Enrich only the most important entities
            if target_entities and display_progress:
                with progress_context("🌟 Enriching priority entities...") as (progress, task):
                    # Focus on performers for web search
                    performer_entities = [e for e in target_entities if e['type'] == 'performer'][:3]
                    if performer_entities and self.tavily_extractor:
                        web_data = {}
                        for entity in performer_entities:
                            try:
                                web_results = self.tavily_extractor.extract_maximum_information(
                                    f"{entity['name']} band music tour",
                                    max_results=2,
                                    search_depth="basic"
                                )
                                if web_results and web_results.get('search_results'):
                                    web_data[entity['name']] = {
                                        'entity_info': entity,
                                        'web_results': web_results,
                                        'summary': web_results.get('ai_answer', {}).get('content', '')
                                    }
                            except Exception as e:
                                logger.warning(f"Web search failed for {entity['name']}: {e}")
                        enrichment_data['web_search'] = web_data
                    
                    # KG enrichment for all priority entities
                    if self.kg_extractor:
                        kg_data = {}
                        for entity in target_entities[:5]:  # Limit KG searches
                            try:
                                kg_entities = self.kg_extractor.extract_entities(
                                    f"{entity['name']} {entity['type']}", 
                                    limit=2
                                )
                                if kg_entities:
                                    kg_data[entity['name']] = {
                                        'entity_info': entity,
                                        'kg_results': kg_entities,
                                        'top_result': kg_entities[0]
                                    }
                            except Exception as e:
                                logger.warning(f"KG search failed for {entity['name']}: {e}")
                        enrichment_data['knowledge_graph'] = kg_data
                    
                    if progress and task:
                        progress.update(task, description="✅ Entity enrichment complete")
            elif target_entities:
                # Same logic without progress display
                performer_entities = [e for e in target_entities if e['type'] == 'performer'][:3]
                if performer_entities and self.tavily_extractor:
                    web_data = {}
                    for entity in performer_entities:
                        try:
                            web_results = self.tavily_extractor.extract_maximum_information(
                                f"{entity['name']} band music tour",
                                max_results=2,
                                search_depth="basic"
                            )
                            if web_results and web_results.get('search_results'):
                                web_data[entity['name']] = {
                                    'entity_info': entity,
                                    'web_results': web_results,
                                    'summary': web_results.get('ai_answer', {}).get('content', '')
                                }
                        except Exception as e:
                            logger.warning(f"Web search failed for {entity['name']}: {e}")
                    enrichment_data['web_search'] = web_data
                
                if self.kg_extractor:
                    kg_data = {}
                    for entity in target_entities[:5]:
                        try:
                            kg_entities = self.kg_extractor.extract_entities(
                                f"{entity['name']} {entity['type']}", 
                                limit=2
                            )
                            if kg_entities:
                                kg_data[entity['name']] = {
                                    'entity_info': entity,
                                    'kg_results': kg_entities,
                                    'top_result': kg_entities[0]
                                }
                        except Exception as e:
                            logger.warning(f"KG search failed for {entity['name']}: {e}")
                    enrichment_data['knowledge_graph'] = kg_data
            
            # STEP 5: Format comprehensive result
            enriched_text = self._format_url_first_enrichment(
                raw_text, all_entities, enrichment_data, website_content
            )
            
            # Get cost summary for this enrichment session
            cost_tracker = get_global_cost_tracker()
            cost_summary = cost_tracker.get_cost_summary()
            
            if display_progress:
                print_success(f"URL-first enrichment complete: {len(enriched_text)} characters of event context")
                print_panel(
                    format_cost_summary(cost_summary),
                    title="💰 Enrichment Cost Summary",
                    style="yellow"
                )
            else:
                logger.info(f"Enrichment cost summary: ${cost_summary.total_cost:.6f} total, {cost_summary.call_count} API calls")
            
            return enriched_text
            
        except Exception as e:
            error_msg = f"Failed to enrich text with URL-first strategy: {e}"
            print_error(str(e))
            logger.exception(error_msg)
            raise TextEnrichmentError(error_msg) from e
    
    def _extract_entities_from_text(self, text: str) -> List[Dict[str, Any]]:
        """
        Extract entities from raw text using OpenRouter.
        
        @param text: Raw text to analyze
        @return: List of extracted entities with types and context
        @raises: EntityExtractionError if extraction fails
        """
        if not self.openrouter_client:
            raise EntityExtractionError("OpenRouter client not available - cannot extract entities")
        
        prompt = ENTITY_EXTRACTION_PROMPT.format(text=text)
        response = self.openrouter_client.generate_text(
            prompt, 
            max_tokens=2048, 
            temperature=0.1
        )
        
        # Parse structured text response
        entities = []
        lines = response.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('ENTITY:'):
                entity_name = line.replace('ENTITY:', '').strip()
                if entity_name:
                    entities.append({
                        "name": entity_name,
                        "type": "entity", 
                        "context": entity_name
                    })
        
        if not entities:
            raise EntityExtractionError(f"No entities found in AI response. Response was: {response}")
        
        logger.info(f"Extracted {len(entities)} entities using OpenRouter")
        return entities
    
    
    def _enrich_with_knowledge_graph(self, entities: List[Dict[str, Any]], all_queries: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
        """
        Enrich entities using Google Knowledge Graph.
        
        @param entities: List of entities to enrich
        @param all_queries: Pre-generated queries for all entities
        @return: Knowledge Graph enrichment data
        """
        if not self.kg_extractor:
            raise TextEnrichmentError("Google KG extractor not available")
        
        kg_data = {}
        
        for entity in entities:
            entity_name = entity['name']
            
            # Get pre-generated query
            entity_queries = all_queries.get(entity_name, {})
            search_query = entity_queries.get('knowledge_graph_query', entity_name)
            
            logger.info(f"KG search for {entity_name}: {search_query}")
            
            # Search for entity in Knowledge Graph
            kg_entities = self.kg_extractor.extract_entities(
                search_query, 
                limit=3
            )
            
            if kg_entities:
                kg_data[entity_name] = {
                    'entity_info': entity,
                    'kg_results': kg_entities,
                    'top_result': kg_entities[0]
                }
                logger.info(f"Found KG data for: {entity_name}")
        
        return kg_data
    
    def _enrich_with_places(self, entities: List[Dict[str, Any]], all_queries: Dict[str, Dict[str, str]], max_places: int) -> Dict[str, Any]:
        """
        Enrich venue entities using Google Places.
        
        @param entities: List of entities to enrich
        @param all_queries: Pre-generated queries for all entities
        @param max_places: Maximum places to search per entity
        @return: Places enrichment data
        """
        if not self.places_extractor:
            raise TextEnrichmentError("Google Places extractor not available")
        
        places_data = {}
        
        for entity in entities:
            entity_name = entity['name']
            
            # Get pre-generated query
            entity_queries = all_queries.get(entity_name, {})
            search_query = entity_queries.get('places_query', entity_name)
            
            logger.info(f"Places search for {entity_name}: {search_query}")
            
            places = self.places_extractor.search_places(
                search_query,
                max_results=max_places
            )
            
            if places:
                places_data[entity_name] = {
                    'entity_info': entity,
                    'places_results': places,
                    'top_result': places[0]
                }
                logger.info(f"Found {len(places)} places for: {entity_name}")
        
        return places_data
    
    def _enrich_with_web_search(self, entities: List[Dict[str, Any]], all_queries: Dict[str, Dict[str, str]], max_results: int) -> Dict[str, Any]:
        """
        Enrich entities using Tavily web search.
        
        @param entities: List of entities to enrich
        @param all_queries: Pre-generated queries for all entities
        @param max_results: Maximum web results per entity
        @return: Web search enrichment data
        """
        if not self.tavily_extractor:
            raise TextEnrichmentError("Tavily extractor not available")
        
        web_data = {}
        
        for entity in entities[:5]:  # Limit web searches to avoid rate limits
            entity_name = entity['name']
            
            # Get pre-generated query
            entity_queries = all_queries.get(entity_name, {})
            search_query = entity_queries.get('web_search_query', entity_name)
            
            logger.info(f"Web search for {entity_name}: {search_query}")
            
            web_results = self.tavily_extractor.extract_maximum_information(
                search_query,
                max_results=max_results,
                search_depth="basic"
            )
            
            if web_results and web_results.get('search_results'):
                web_data[entity_name] = {
                    'entity_info': entity,
                    'web_results': web_results,
                    'summary': web_results.get('ai_answer', {}).get('content', '')
                }
                logger.info(f"Found web data for: {entity_name}")
        
        return web_data
    
    def _format_url_first_enrichment(
        self,
        original_text: str,
        all_entities: List[Dict[str, Any]],
        enrichment_data: Dict[str, Any],
        website_content: str
    ) -> str:
        """
        Format URL-first enrichment results into comprehensive event context.
        
        @param original_text: Original poster text
        @param all_entities: All extracted entities
        @param enrichment_data: All enrichment data
        @param website_content: Crawled website content
        @return: Formatted comprehensive event information
        """
        sections = []
        
        # Header
        sections.append("=== EVENT ENRICHMENT (URL-FIRST STRATEGY) ===")
        sections.append(f"Processing Date: {datetime.now().isoformat()}")
        sections.append("")
        
        # Original poster text
        sections.append("=== ORIGINAL POSTER TEXT ===")
        sections.append(original_text)
        sections.append("")
        
        # Website content summary
        website_data = enrichment_data.get('website_content', {})
        if website_data.get('content_extracted'):
            sections.append("=== WEBSITE CONTENT DISCOVERED ===")
            urls = website_data.get('urls_found', [])
            sections.append(f"URLs Found: {', '.join(urls)}")
            sections.append(f"Content Length: {website_data.get('content_length', 0)} characters")
            sections.append(f"Content Preview: {website_data.get('raw_content', '')[:500]}...")
            sections.append("")
        
        # Location information
        location_info = enrichment_data.get('location', {})
        if location_info:
            sections.append("=== LOCATION INFORMATION ===")
            for key, value in location_info.items():
                if value:
                    sections.append(f"{key.capitalize()}: {value}")
            sections.append("")
        
        # Venue details from Places API
        places_data = enrichment_data.get('places', {})
        if places_data:
            sections.append("=== VENUE DETAILS ===")
            for search_term, data in places_data.items():
                top_place = data.get('top_result', {})
                if top_place:
                    sections.append(f"**{search_term}**")
                    sections.append(f"Name: {top_place.get('name', 'N/A')}")
                    sections.append(f"Address: {top_place.get('address', 'N/A')}")
                    sections.append(f"Rating: {top_place.get('rating', 0):.1f}/5.0 ({top_place.get('user_rating_count', 0)} reviews)")
                    if top_place.get('website'):
                        sections.append(f"Website: {top_place['website']}")
                    if top_place.get('phone_international'):
                        sections.append(f"Phone: {top_place['phone_international']}")
                    sections.append("")
        
        # Extracted entities by type
        sections.append("=== EXTRACTED ENTITIES BY TYPE ===")
        entity_types = {}
        for entity in all_entities:
            entity_type = entity['type']
            if entity_type not in entity_types:
                entity_types[entity_type] = []
            entity_types[entity_type].append(entity['name'])
        
        for entity_type, names in entity_types.items():
            sections.append(f"{entity_type.upper()}S: {', '.join(set(names))}")  # Remove duplicates
        sections.append("")
        
        # Performer enrichment
        web_data = enrichment_data.get('web_search', {})
        if web_data:
            sections.append("=== PERFORMER INFORMATION ===")
            for entity_name, data in web_data.items():
                sections.append(f"**{entity_name}**")
                summary = data.get('summary', '')
                if summary:
                    sections.append(f"Summary: {summary}")
                
                web_results = data.get('web_results', {})
                search_results = web_results.get('search_results', [])
                if search_results:
                    sections.append("Recent Information:")
                    for i, result in enumerate(search_results[:2], 1):
                        sections.append(f"{i}. {result.get('title', 'N/A')}")
                        if result.get('content'):
                            content_preview = result['content'][:150] + "..." if len(result['content']) > 150 else result['content']
                            sections.append(f"   {content_preview}")
                sections.append("")
        
        # Knowledge Graph enrichment
        kg_data = enrichment_data.get('knowledge_graph', {})
        if kg_data:
            sections.append("=== KNOWLEDGE GRAPH INFORMATION ===")
            for entity_name, data in kg_data.items():
                top_result = data.get('top_result', {})
                if top_result:
                    sections.append(f"**{entity_name}**")
                    sections.append(f"Description: {top_result.get('description', 'N/A')}")
                    sections.append(f"Types: {', '.join(top_result.get('types', []))}")
                    if top_result.get('url'):
                        sections.append(f"Official URL: {top_result['url']}")
                    sections.append("")
        
        # Summary with cost information
        cost_tracker = get_global_cost_tracker()
        cost_summary = cost_tracker.get_cost_summary()
        
        sections.append("=== ENRICHMENT SUMMARY ===")
        sections.append(f"Original Text Length: {len(original_text)} characters")
        sections.append(f"Total Entities Found: {len(all_entities)}")
        sections.append(f"URLs Discovered: {len(website_data.get('urls_found', []))}")
        sections.append(f"Website Content: {'Yes' if website_data.get('content_extracted') else 'No'}")
        sections.append(f"Location Identified: {'Yes' if location_info else 'No'}")
        sections.append(f"Venue Details: {'Yes' if places_data else 'No'}")
        sections.append(f"Performer Enrichment: {len(web_data)} performers")
        sections.append(f"Knowledge Graph Results: {len(kg_data)} entities")
        sections.append("")
        sections.append("=== COST BREAKDOWN ===")
        sections.append(f"Total Cost: ${cost_summary.total_cost:.6f}")
        sections.append(f"Total API Calls: {cost_summary.call_count}")
        for provider, cost in cost_summary.costs_by_provider.items():
            calls = cost_summary.calls_by_provider[provider]
            if calls > 0:
                sections.append(f"{provider.value.replace('_', ' ').title()}: ${cost:.6f} ({calls} calls)")
        
        return "\n".join(sections)

    def _format_filtered_data(
        self, 
        original_text: str, 
        entities: List[Dict[str, Any]], 
        filtered_data: Dict[str, Any]
    ) -> str:
        """
        Format filtered enrichment data into comprehensive text output.
        
        @param original_text: Original extracted text
        @param entities: Extracted entities
        @param filtered_data: Filtered enrichment data
        @return: Formatted enrichment text with all relevant information
        """
        enriched_sections = []
        
        # Header with original text
        enriched_sections.append("=== ORIGINAL EXTRACTED TEXT ===")
        enriched_sections.append(original_text)
        enriched_sections.append("")
        
        # Entity summary
        enriched_sections.append("=== IDENTIFIED ENTITIES ===")
        entity_names = [e['name'] for e in entities]
        enriched_sections.append(f"Entities: {', '.join(entity_names)}")
        enriched_sections.append("")
        
        # Knowledge Graph enrichment (filtered)
        kg_data = filtered_data.get('knowledge_graph', {})
        if kg_data:
            enriched_sections.append("=== KNOWLEDGE GRAPH ENRICHMENT ===")
            for entity_name, data in kg_data.items():
                top_result = data.get('top_result')
                if top_result:
                    enriched_sections.append(f"**{entity_name}**")
                    enriched_sections.append(f"Description: {top_result.get('description', 'N/A')}")
                    enriched_sections.append(f"Types: {', '.join(top_result.get('types', []))}")
                    if top_result.get('url'):
                        enriched_sections.append(f"Official URL: {top_result['url']}")
                    if top_result.get('same_as'):
                        enriched_sections.append(f"Related Links: {', '.join(top_result['same_as'][:3])}")
                    enriched_sections.append("")
        
        # Places enrichment (filtered)
        places_data = filtered_data.get('places', {})
        if places_data:
            enriched_sections.append("=== VENUE & LOCATION INFORMATION ===")
            for entity_name, data in places_data.items():
                places = data.get('places_results', [])
                if places:
                    top_place = places[0]
                    enriched_sections.append(f"**{entity_name}**")
                    enriched_sections.append(f"Full Name: {top_place.get('name', 'N/A')}")
                    enriched_sections.append(f"Address: {top_place.get('address', 'N/A')}")
                    enriched_sections.append(f"Rating: {top_place.get('rating', 0):.1f}/5.0 ({top_place.get('user_rating_count', 0)} reviews)")
                    if top_place.get('website'):
                        enriched_sections.append(f"Website: {top_place['website']}")
                    if top_place.get('phone_international'):
                        enriched_sections.append(f"Phone: {top_place['phone_international']}")
                    if top_place.get('google_maps_uri'):
                        enriched_sections.append(f"Google Maps: {top_place['google_maps_uri']}")
                    
                    # Opening hours
                    current_hours = top_place.get('current_opening_hours', {})
                    if current_hours.get('openNow') is not None:
                        status = "Open Now" if current_hours.get('openNow') else "Closed Now"
                        enriched_sections.append(f"Status: {status}")
                    
                    # Price level
                    if top_place.get('price_level'):
                        price_map = {
                            "PRICE_LEVEL_FREE": "Free",
                            "PRICE_LEVEL_INEXPENSIVE": "Inexpensive ($)",
                            "PRICE_LEVEL_MODERATE": "Moderate ($$)",
                            "PRICE_LEVEL_EXPENSIVE": "Expensive ($$$)",
                            "PRICE_LEVEL_VERY_EXPENSIVE": "Very Expensive ($$$$)"
                        }
                        price_desc = price_map.get(top_place['price_level'], top_place['price_level'])
                        enriched_sections.append(f"Price Level: {price_desc}")
                    
                    enriched_sections.append("")
        
        # Web search enrichment (filtered)
        web_data = filtered_data.get('web_search', {})
        if web_data:
            enriched_sections.append("=== WEB SEARCH ENRICHMENT ===")
            for entity_name, data in web_data.items():
                summary = data.get('summary', '')
                web_results = data.get('web_results', {})
                
                enriched_sections.append(f"**{entity_name}**")
                if summary:
                    enriched_sections.append(f"Summary: {summary}")
                
                # Add top search results
                search_results = web_results.get('search_results', [])
                if search_results:
                    enriched_sections.append("Top Results:")
                    for i, result in enumerate(search_results[:3], 1):
                        enriched_sections.append(f"{i}. {result.get('title', 'N/A')}")
                        enriched_sections.append(f"   URL: {result.get('url', 'N/A')}")
                        if result.get('content'):
                            content_preview = result['content'][:200] + "..." if len(result['content']) > 200 else result['content']
                            enriched_sections.append(f"   Content: {content_preview}")
                
                enriched_sections.append("")
        
        # Final summary
        enriched_sections.append("=== ENRICHMENT SUMMARY ===")
        enriched_sections.append(f"Original Text Length: {len(original_text)} characters")
        enriched_sections.append(f"Entities Identified: {len(entities)}")
        enriched_sections.append(f"Knowledge Graph Results: {len(kg_data)}")
        enriched_sections.append(f"Places Found: {len(places_data)}")
        enriched_sections.append(f"Web Search Results: {len(web_data)}")
        enriched_sections.append(f"Enrichment Timestamp: {datetime.now().isoformat()}")
        
        return "\n".join(enriched_sections)
    
    def _basic_aggregate_enrichment_data(
        self, 
        original_text: str, 
        entities: List[Dict[str, Any]], 
        enrichment_data: Dict[str, Any]
    ) -> str:
        """
        Aggregate all enrichment data into comprehensive context-rich text.
        
        @param original_text: Original extracted text
        @param entities: Extracted entities
        @param enrichment_data: All enrichment data from various sources
        @return: Aggregated enriched text
        """
        try:
            enriched_sections = []
            
            # Header with original text
            enriched_sections.append("=== ORIGINAL EXTRACTED TEXT ===")
            enriched_sections.append(original_text)
            enriched_sections.append("")
            
            # Entity summary
            enriched_sections.append("=== IDENTIFIED ENTITIES ===")
            entity_types = {}
            for entity in entities:
                entity_type = entity['type']
                if entity_type not in entity_types:
                    entity_types[entity_type] = []
                entity_types[entity_type].append(entity['name'])
            
            for entity_type, names in entity_types.items():
                enriched_sections.append(f"{entity_type.upper()}S: {', '.join(names)}")
            enriched_sections.append("")
            
            # Knowledge Graph enrichment
            kg_data = enrichment_data.get('knowledge_graph', {})
            if kg_data:
                enriched_sections.append("=== KNOWLEDGE GRAPH ENRICHMENT ===")
                for entity_name, data in kg_data.items():
                    top_result = data.get('top_result')
                    if top_result:
                        enriched_sections.append(f"**{entity_name}**")
                        enriched_sections.append(f"Description: {top_result.get('description', 'N/A')}")
                        enriched_sections.append(f"Types: {', '.join(top_result.get('types', []))}")
                        if top_result.get('url'):
                            enriched_sections.append(f"Official URL: {top_result['url']}")
                        if top_result.get('same_as'):
                            enriched_sections.append(f"Related Links: {', '.join(top_result['same_as'][:3])}")
                        enriched_sections.append("")
            
            # Places enrichment
            places_data = enrichment_data.get('places', {})
            if places_data:
                enriched_sections.append("=== VENUE & LOCATION INFORMATION ===")
                for entity_name, data in places_data.items():
                    places = data.get('places_results', [])
                    if places:
                        top_place = places[0]
                        enriched_sections.append(f"**{entity_name}**")
                        enriched_sections.append(f"Full Name: {top_place.get('name', 'N/A')}")
                        enriched_sections.append(f"Address: {top_place.get('address', 'N/A')}")
                        enriched_sections.append(f"Rating: {top_place.get('rating', 0):.1f}/5.0 ({top_place.get('user_rating_count', 0)} reviews)")
                        if top_place.get('website'):
                            enriched_sections.append(f"Website: {top_place['website']}")
                        if top_place.get('phone_international'):
                            enriched_sections.append(f"Phone: {top_place['phone_international']}")
                        if top_place.get('google_maps_uri'):
                            enriched_sections.append(f"Google Maps: {top_place['google_maps_uri']}")
                        
                        # Opening hours
                        current_hours = top_place.get('current_opening_hours', {})
                        if current_hours.get('openNow') is not None:
                            status = "Open Now" if current_hours.get('openNow') else "Closed Now"
                            enriched_sections.append(f"Status: {status}")
                        
                        # Price level
                        if top_place.get('price_level'):
                            price_map = {
                                "PRICE_LEVEL_FREE": "Free",
                                "PRICE_LEVEL_INEXPENSIVE": "Inexpensive ($)",
                                "PRICE_LEVEL_MODERATE": "Moderate ($$)",
                                "PRICE_LEVEL_EXPENSIVE": "Expensive ($$$)",
                                "PRICE_LEVEL_VERY_EXPENSIVE": "Very Expensive ($$$$)"
                            }
                            price_desc = price_map.get(top_place['price_level'], top_place['price_level'])
                            enriched_sections.append(f"Price Level: {price_desc}")
                        
                        enriched_sections.append("")
            
            # Web search enrichment
            web_data = enrichment_data.get('web_search', {})
            if web_data:
                enriched_sections.append("=== WEB SEARCH ENRICHMENT ===")
                for entity_name, data in web_data.items():
                    summary = data.get('summary', '')
                    web_results = data.get('web_results', {})
                    
                    enriched_sections.append(f"**{entity_name}**")
                    if summary:
                        enriched_sections.append(f"Summary: {summary}")
                    
                    # Add top search results
                    search_results = web_results.get('search_results', [])
                    if search_results:
                        enriched_sections.append("Top Results:")
                        for i, result in enumerate(search_results[:3], 1):
                            enriched_sections.append(f"{i}. {result.get('title', 'N/A')}")
                            enriched_sections.append(f"   URL: {result.get('url', 'N/A')}")
                            if result.get('content'):
                                content_preview = result['content'][:200] + "..." if len(result['content']) > 200 else result['content']
                                enriched_sections.append(f"   Content: {content_preview}")
                    
                    enriched_sections.append("")
            
            # Final summary
            enriched_sections.append("=== ENRICHMENT SUMMARY ===")
            enriched_sections.append(f"Original Text Length: {len(original_text)} characters")
            enriched_sections.append(f"Entities Identified: {len(entities)}")
            enriched_sections.append(f"Knowledge Graph Results: {len(kg_data)}")
            enriched_sections.append(f"Places Found: {len(places_data)}")
            enriched_sections.append(f"Web Search Results: {len(web_data)}")
            enriched_sections.append(f"Enrichment Timestamp: {datetime.now().isoformat()}")
            
            return "\n".join(enriched_sections)
            
        except Exception as e:
            raise EnrichmentAggregationError(f"Failed to aggregate enrichment data: {e}") from e


# Convenience function for simple usage
def enrich_text(
    raw_text: str,
    max_entities: int = DEFAULT_MAX_ENTITIES,
    display_progress: bool = False
) -> str:
    """
    Convenience function for simple text enrichment.
    
    @param raw_text: Raw text to enrich
    @type raw_text: str
    @param max_entities: Maximum entities to extract and enrich
    @type max_entities: int
    @param display_progress: Whether to show progress indicators
    @type display_progress: bool
    @return: Enriched text with comprehensive context
    @rtype: str
    @raises: TextEnrichmentError if enrichment fails
    """
    enricher = TextEnricher()
    return enricher.enrich_text(raw_text, max_entities=max_entities, display_progress=display_progress)


def main():
    """Main CLI function for text enrichment tool."""
    import sys
    
    # Setup Rich logging for CLI
    setup_rich_logging()
    
    if len(sys.argv) < 2:
        print_panel(
            "[cyan]Usage:[/cyan] python -m de_onderbuik.enrich_text <text_file_or_text> [max_entities]\n\n"
            "[yellow]Examples:[/yellow]\n"
            "  python -m de_onderbuik.enrich_text 'LOOSE ENDS\\nTHE BUG CLUB\\nSATURDAY 23 AUGUST'\n"
            "  python -m de_onderbuik.enrich_text extracted_text.txt\n"
            "  python -m de_onderbuik.enrich_text 'text' 5",
            title="📝 Text Enrichment Tool",
            style="blue"
        )
        sys.exit(1)
    
    text_input = sys.argv[1]
    max_entities = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_MAX_ENTITIES
    
    # Determine if input is a file or direct text
    if os.path.exists(text_input) and os.path.isfile(text_input):
        try:
            with open(text_input, 'r', encoding='utf-8') as f:
                raw_text = f.read()
            print_panel(f"📁 Loaded text from file: {text_input}", style="blue")
        except Exception as e:
            print_error(f"Failed to read file: {e}")
            sys.exit(1)
    else:
        raw_text = text_input
        print_panel("📝 Processing direct text input", style="blue")
    
    try:
        # Display welcome header
        print_panel("🤖 [bold]Text Enrichment and Entity Analysis Tool[/bold]", style="bold magenta", fit=True)
        
        # Process the text with progress display
        enricher = TextEnricher()
        enriched_text = enricher.enrich_text(raw_text, max_entities=max_entities, display_progress=True)
        
        # Display final result
        print_panel(enriched_text, title="📋 Enriched Text Output", style="green")
        
    except KeyboardInterrupt:
        print_error("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print_error(f"Fatal Error: {str(e)}")
        sys.exit(1)


# CLI interface for direct usage
if __name__ == "__main__":
    main()
