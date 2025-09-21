"""
Entity Extraction Service - Intelligent Entity Detection and Classification

Purpose:
    Extracts and classifies entities from raw text using OpenRouter LLM.
    Focuses on identifying performers, venues, events, and other relevant
    entities from poster text and website content.

Critical Components:
    - OpenRouterEntityExtractor: Main entity extraction implementation
    - LLM-based entity classification for context-aware categorization
    - Location extraction with structured parsing
    - Website content entity extraction for event details
    - URL detection and normalization utilities

Navigation Guide:
    1. OpenRouterEntityExtractor.extract_entities() for main text analysis
    2. extract_location() for location-specific extraction
    3. extract_entities_from_website() for web content analysis
    4. classify_entity_with_context() for intelligent entity classification
    5. _extract_urls_from_text() for URL discovery

Design Decisions:
    - OpenRouter LLM for intelligent, context-aware entity extraction
    - LLM-based classification instead of keyword matching
    - Structured prompts with clear output format requirements
    - Entity type classification based on music/event context
    - Graceful degradation when LLM is unavailable
    - URL normalization for consistent processing
    - Confidence scoring based on extraction method

Dependencies:
    - Used by: EnrichmentOrchestrator for entity discovery
    - Depends on: OpenRouter client, enrichment contracts
    - External: OpenRouter API for LLM-based extraction

Example Usage:
    extractor = OpenRouterEntityExtractor(openrouter_client)
    entities = extractor.extract_entities("RADIOHEAD LIVE AT ZIGGO DOME")
    location = extractor.extract_location("ZIGGO DOME AMSTERDAM")

Performance Notes:
    - Entity extraction: 1-3 seconds per text block
    - Memory usage: ~2-5MB per extraction request
    - Batch processing for multiple texts recommended
    - LLM timeout: 30 seconds with retry logic
"""

import re
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime

# OpenRouterClient imported where needed to avoid circular imports
from de_onderbuik.enrichment.contracts import (
    EntityExtractor, EntityData, LocationData, 
    EntityExtractionError
)

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# PROMPTS - Critical behavioral contracts for LLM components
# ============================================================================

ENTITY_EXTRACTION_PROMPT = """
Analyze the text extracted from a music event poster and identify all meaningful entities.

{vision_context}

ENTITY IDENTIFICATION TASK:
Extract each distinct name, term, or item that could be relevant to a music event:

1. PERFORMER/ARTIST/BAND NAMES:
   - Keep complete multi-word names together (e.g., "The Bug Club", "Loose Ends")
   - Include opening acts, supporting acts, headliners
   - Include DJs, bands, musicians, performers

2. VENUE/LOCATION NAMES:
   - Music venues, clubs, theaters, halls
   - Keep complete venue names together
   - Include location details if part of venue name

3. EVENT/FESTIVAL NAMES:
   - Event titles, festival names, show names
   - Keep complete event names together

4. OTHER RELEVANT ENTITIES:
   - Dates and times (e.g., "August 16", "8 PM")
   - Prices and costs (e.g., "€15", "Free entry")
   - Websites and URLs (e.g., "looseendsfestival.nl")
   - Organizers or promoters

IMPORTANT CONTEXT RULES:
- Combine multi-word names that clearly belong together
- Examples of complete entities:
  * "The Bug Club" (band name)
  * "Loose Ends" (event name)
  * "Femme Fugazi" (performer name)
  * "Beton-T Utrecht" (venue name)
  * "TivoliVredenburg" (venue name)

- Use the vision context to understand the poster's visual layout and identify:
  * Main performers vs supporting acts
  * Event type (concert, festival, club night)
  * Venue characteristics (underground, mainstream, formal, casual)
  * Audience type and event scale

- Pay attention to text formatting and positioning:
  * Headlines and main text are usually most important
  * Smaller text might be supporting information
  * Repeated names might indicate importance

OUTPUT FORMAT:
List each entity on a separate line using this format:
ENTITY: [complete entity name]

Examples:
ENTITY: The Bug Club
ENTITY: Loose Ends Festival
ENTITY: Beton-T Utrecht
ENTITY: August 16
ENTITY: €15-€20
ENTITY: looseendsfestival.nl

TEXT TO ANALYZE:
{text}
"""

LOCATION_EXTRACTION_PROMPT = """
Extract location information from this music event poster text.

{vision_context}

LOCATION IDENTIFICATION TASK:
Look for specific location information relevant to music events:

1. VENUE NAMES:
   - Music venues, clubs, theaters, halls
   - Complete venue names (e.g., "TivoliVredenburg", "Beton-T Utrecht")
   - Concert halls, arenas, stadiums

2. ADDRESS INFORMATION:
   - Street addresses where venues are located
   - Building numbers and street names
   - Complete address information

3. GEOGRAPHIC DETAILS:
   - City names (e.g., "Amsterdam", "Utrecht", "Rotterdam")
   - Neighborhood or area names (e.g., "De Pijp", "City Center")
   - Postal codes if mentioned
   - Country names (usually "Netherlands" for Dutch events)

4. LOCATION CONTEXT:
   - Venue districts or areas
   - Transportation information (near metro, train station)
   - Parking or accessibility information

CONTEXT CONSIDERATIONS:
- Use vision context to understand the poster's geographic setting
- Consider typical Dutch city names and venue locations
- Look for venue chains or well-known music locations
- Consider event scale when interpreting location details

VISUAL CONTEXT INDICATORS:
- City skyline or landmarks in the background
- Venue architecture or style visible in the poster
- Geographic positioning of text elements
- Event scale suggested by venue type

OUTPUT FORMAT:
List each location element on a separate line:

VENUE: [complete venue name]
ADDRESS: [street address or location details]
CITY: [city name]
AREA: [neighborhood or district]
POSTAL_CODE: [postal code if available]
COUNTRY: [country name]

Examples:
VENUE: TivoliVredenburg
CITY: Utrecht
COUNTRY: Netherlands

VENUE: Beton-T
CITY: Utrecht
AREA: Industrial area

TEXT TO ANALYZE: {text}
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

# ============================================================================
# LLM-BASED ENTITY CLASSIFICATION PROMPT
# ============================================================================

ENTITY_CLASSIFICATION_PROMPT = """
Analyze the following entity and classify it based on the poster context and enrichment context.

ENTITY TO CLASSIFY: {entity_name}

POSTER TEXT CONTEXT:
{poster_text}

{vision_context_section}

{enrichment_context_section}

CLASSIFICATION TASK:
Determine what type of entity this is in the context of an event poster and enrichment process.

CLASSIFICATION OPTIONS:
- 'performer': Artist, band, musician, DJ, or any performing entity
- 'venue': Location, theater, club, hall, or place where event is held
- 'event': The event name, festival name, or show title
- 'organizer': Event organizer, promoter, or production company
- 'website': URL, domain, or web address
- 'location': City, neighborhood, or geographic area
- 'datetime': Date, time, or schedule information
- 'price': Ticket price, cost, or fee information
- 'unknown': Cannot determine from context

CONTEXT CONSIDERATIONS:
- Use the full poster context to understand relationships between entities
- Consider visual context if available from poster analysis
- Look for performing indicators: "lineup", "performing", "artists", "bands", "featuring", "presents"
- Look for venue indicators: "at", "location", "venue", "club", "theater", city names in context
- Look for event indicators: festival names, event titles, show names
- If entity appears in multiple contexts, use the most likely classification based on enrichment context
- Consider entity names that might be ambiguous (e.g., "The Bug Club" could be venue or performer)

RESPONSE FORMAT:
Provide your classification in this JSON format:
{{
    "classification": "performer|venue|event|organizer|website|location|datetime|price|unknown",
    "confidence": 0.0-1.0,
    "reasoning": "Brief explanation of classification decision",
    "context_used": "List of context sources that influenced the decision"
}}

Analyze carefully and provide accurate classification:
"""

# ============================================================================
# URL EXTRACTION PATTERNS
# ============================================================================

URL_PATTERNS = [
    r'https?://[^\s\n\r]+',  # Standard HTTP/HTTPS URLs
    r'www\.[^\s\n\r]+\.[a-z]{2,}',  # www.domain.com format
    r'[a-zA-Z0-9-]+\.[a-z]{2,}(?:/[^\s]*)?',  # domain.com format
]

# ============================================================================
# IMPLEMENTATION
# ============================================================================

from de_onderbuik.core.openrouter import OpenRouterClient, OpenRouterAPIError

class OpenRouterEntityExtractor:
    """
    OpenRouter-based entity extraction service.
    
    Uses LLM for intelligent entity detection and classification
    with structured prompt engineering for consistent results.
    """
    
    def __init__(self, openrouter_client: Optional[OpenRouterClient]):
        """
        Initialize entity extractor.
        
        @param openrouter_client: OpenRouter client for LLM extraction
        """
        self.client = openrouter_client
        self.logger = logging.getLogger(__name__)
        
        if not self.client:
            error_msg = "OpenRouter client not available - entity extraction cannot function without it"
            self.logger.error(error_msg)
            self.logger.error("This is a critical error that prevents proper entity extraction.")
            self.logger.error("Please ensure OpenRouter client is properly initialized before using entity extraction.")
            raise SystemExit(f"CRITICAL: {error_msg}")
    
    def extract_entities(self, text: str, vision_context: str = "") -> List[EntityData]:
        """
        Extract structured entities from raw text using LLM with context-aware classification.

        @param text: Raw text to analyze for entities
        @param vision_context: Optional vision context from poster analysis
        @return: List of extracted entities with metadata
        @raises: EntityExtractionError if extraction fails
        """
        if not self.client:
            error_msg = "OpenRouter client not available during entity extraction - this should not happen"
            self.logger.error(error_msg)
            self.logger.error("OpenRouterEntityExtractor was initialized with None client but is being used")
            raise SystemExit(f"CRITICAL: {error_msg}")

        if not text or not text.strip():
            return []

        try:
            self.logger.info(f"Extracting entities from text: {len(text)} characters")

            prompt = ENTITY_EXTRACTION_PROMPT.format(
                text=text,
                vision_context=f"POSTER CONTEXT FROM VISION ANALYSIS:\n{vision_context}\n\n" if vision_context else ""
            )
            response = self.client.generate_text(
                prompt,
                max_tokens=2048,
                temperature=0.1
            )

            entities = self._parse_entity_response(response, source="text_extraction", poster_text=text, vision_context=vision_context)

            self.logger.info(f"Extracted {len(entities)} entities from text with context-aware classification")
            return entities

        except OpenRouterAPIError as e:
            error_msg = f"OpenRouter API failed during entity extraction: {e}"
            self.logger.error(error_msg)
            raise EntityExtractionError(error_msg, provider="openrouter") from e

        except Exception as e:
            error_msg = f"Unexpected error during entity extraction: {e}"
            self.logger.exception(error_msg)
            raise EntityExtractionError(error_msg) from e
    
    def extract_location(self, text: str, vision_context: str = "") -> Optional[LocationData]:
        """
        Extract location information from text using LLM.

        @param text: Raw text to analyze for location data
        @param vision_context: Optional vision context from poster analysis
        @return: Location information or None if extraction fails
        """
        if not self.client or not text or not text.strip():
            return None

        try:
            self.logger.debug(f"Extracting location from text: {len(text)} characters")

            prompt = LOCATION_EXTRACTION_PROMPT.format(
                text=text,
                vision_context=f"POSTER CONTEXT FROM VISION ANALYSIS:\n{vision_context}\n\n" if vision_context else ""
            )
            response = self.client.generate_text(
                prompt,
                max_tokens=1024,
                temperature=0.1
            )

            location_data = self._parse_location_response(response)

            if location_data and any([
                location_data.venue, location_data.city,
                location_data.address, location_data.country
            ]):
                self.logger.info(f"Extracted location: {location_data.city or 'Unknown city'}")
                return location_data

            return None

        except Exception as e:
            self.logger.warning(f"Location extraction failed: {e}")
            return None
    
    def extract_entities_from_website(self, content: str) -> List[EntityData]:
        """
        Extract entities from website content using specialized prompt.
        
        @param content: Website content in markdown format
        @return: List of extracted entities from web content
        """
        if not self.client or not content or not content.strip():
            return []
        
        try:
            self.logger.info(f"Extracting entities from website content: {len(content)} characters")
            
            prompt = EVENT_ENTITY_EXTRACTION_PROMPT.format(website_content=content)
            response = self.client.generate_text(
                prompt, 
                max_tokens=2048, 
                temperature=0.1
            )
            
            entities = self._parse_website_entity_response(response)
            
            self.logger.info(f"Extracted {len(entities)} entities from website content")
            return entities
            
        except Exception as e:
            self.logger.warning(f"Website entity extraction failed: {e}")
            return []
    
    def extract_urls(self, text: str) -> List[str]:
        """
        Extract and normalize URLs from text.

        @param text: Text to search for URLs
        @return: List of normalized URLs
        """
        urls = []
        text_lower = text.lower()

        for pattern in URL_PATTERNS:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                url = self._normalize_url(match.strip())
                if url and len(url) > 8 and url not in urls:
                    urls.append(url)

        self.logger.info(f"Extracted {len(urls)} URLs from text")
        return urls

    def classify_entity_with_context(
        self,
        entity_name: str,
        poster_text: str = "",
        vision_context: str = "",
        enrichment_context: str = ""
    ) -> Dict[str, Any]:
        """
        Classify entity type using LLM with full context awareness.

        @param entity_name: Name of the entity to classify
        @param poster_text: Original poster text for context
        @param vision_context: Vision analysis context from poster
        @param enrichment_context: Additional context from enrichment process
        @return: Dictionary with classification, confidence, reasoning, and context_used
        """
        if not self.client:
            error_msg = "CRITICAL: OpenRouter not available for entity classification. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg)

        if not entity_name or not entity_name.strip():
            return {
                'classification': 'unknown',
                'confidence': 0.0,
                'reasoning': 'Empty entity name provided',
                'context_used': 'none'
            }

        try:
            self.logger.info(f"Classifying entity with LLM: {entity_name}")

            # Build context sections
            vision_section = f"VISUAL CONTEXT:\n{vision_context}\n\n" if vision_context else ""
            enrichment_section = f"ENRICHMENT CONTEXT:\n{enrichment_context}\n\n" if enrichment_context else ""

            prompt = ENTITY_CLASSIFICATION_PROMPT.format(
                entity_name=entity_name,
                poster_text=poster_text,
                vision_context_section=vision_section,
                enrichment_context_section=enrichment_section
            )

            response = self.client.generate_text(
                prompt,
                max_tokens=1024,
                temperature=0.1
            )

            # Parse JSON response
            try:
                # Try to extract JSON from response
                import json
                json_start = response.find('{')
                json_end = response.rfind('}') + 1

                if json_start >= 0 and json_end > json_start:
                    json_str = response[json_start:json_end]
                    result = json.loads(json_str)

                    # Validate result structure
                    if 'classification' in result and 'confidence' in result:
                        self.logger.info(f"Successfully classified {entity_name} as {result['classification']} (confidence: {result['confidence']})")
                        return result

                # Fallback: try to extract from text response
                result = self._parse_classification_response(response)
                if result:
                    return result

            except json.JSONDecodeError as e:
                error_msg = f"CRITICAL: Failed to parse JSON response from LLM for entity classification: {e}. This is a bug and the program must exit."
                self.logger.error(error_msg)
                raise SystemExit(error_msg) from e

        except Exception as e:
            error_msg = f"CRITICAL: Entity classification failed for {entity_name}: {e}. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg) from e

    def _parse_classification_response(self, response: str) -> Optional[Dict[str, Any]]:
        """Parse non-JSON classification response from LLM."""
        response_lower = response.lower()

        # Look for classification keywords
        classifications = {
            'performer': ['performer', 'artist', 'band', 'musician', 'dj'],
            'venue': ['venue', 'location', 'theater', 'club', 'hall'],
            'event': ['event', 'festival', 'show', 'concert'],
            'organizer': ['organizer', 'promoter', 'production'],
            'website': ['website', 'url', 'domain'],
            'location': ['city', 'neighborhood', 'area'],
            'datetime': ['date', 'time', 'schedule'],
            'price': ['price', 'cost', 'fee', 'ticket']
        }

        best_match = 'unknown'
        best_score = 0

        for classification, keywords in classifications.items():
            score = sum(1 for keyword in keywords if keyword in response_lower)
            if score > best_score:
                best_score = score
                best_match = classification

        if best_score > 0:
            return {
                'classification': best_match,
                'confidence': min(best_score * 0.3, 0.8),  # Cap at 0.8 for non-JSON parsing
                'reasoning': f'Parsed from text response, found {best_score} matching keywords',
                'context_used': 'partial'
            }

        return None
    
    def _parse_entity_response(self, response: str, source: str, poster_text: str = "", vision_context: str = "") -> List[EntityData]:
        """Parse LLM response for entity extraction with context-aware classification."""
        entities = []
        lines = response.split('\n')

        for line in lines:
            line = line.strip()
            if line.startswith('ENTITY:'):
                entity_name = line.replace('ENTITY:', '').strip()
                if entity_name:
                    # Use LLM-based classification with context
                    classification_result = self.classify_entity_with_context(
                        entity_name,
                        poster_text=poster_text,
                        vision_context=vision_context,
                        enrichment_context=""  # Will be added later if needed
                    )

                    entity_type = classification_result['classification']
                    confidence = classification_result['confidence']

                    entities.append(EntityData(
                        name=entity_name,
                        entity_type=entity_type,
                        context=classification_result.get('reasoning', entity_name),
                        confidence=confidence,
                        source=source,
                        metadata={
                            'classification_confidence': confidence,
                            'classification_method': 'llm_context_aware',
                            'context_used': classification_result.get('context_used', 'none')
                        }
                    ))

        return entities
    
    def _parse_location_response(self, response: str) -> Optional[LocationData]:
        """Parse LLM response for location extraction."""
        location_data = LocationData()
        lines = response.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('VENUE:'):
                venue = line.replace('VENUE:', '').strip()
                if venue and venue.lower() not in ['n/a', 'none', '']:
                    location_data.venue = venue
            elif line.startswith('ADDRESS:'):
                address = line.replace('ADDRESS:', '').strip()
                if address and address.lower() not in ['n/a', 'none', '']:
                    location_data.address = address
            elif line.startswith('CITY:'):
                city = line.replace('CITY:', '').strip()
                if city and city.lower() not in ['n/a', 'none', '']:
                    location_data.city = city
            elif line.startswith('AREA:'):
                area = line.replace('AREA:', '').strip()
                if area and area.lower() not in ['n/a', 'none', '']:
                    location_data.area = area
            elif line.startswith('COUNTRY:'):
                country = line.replace('COUNTRY:', '').strip()
                if country and country.lower() not in ['n/a', 'none', '']:
                    location_data.country = country
        
        return location_data
    
    def _parse_website_entity_response(self, response: str) -> List[EntityData]:
        """Parse LLM response for website entity extraction."""
        entities = []
        lines = response.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('PERFORMER:'):
                name = line.replace('PERFORMER:', '').strip()
                if name:
                    entities.append(EntityData(
                        name=name,
                        entity_type="performer",
                        context="extracted from event website",
                        confidence=0.95,
                        source="website_extraction"
                    ))
            elif line.startswith('VENUE:'):
                name = line.replace('VENUE:', '').strip()
                if name:
                    entities.append(EntityData(
                        name=name,
                        entity_type="venue",
                        context="extracted from event website",
                        confidence=0.9,
                        source="website_extraction"
                    ))
            elif line.startswith('ORGANIZER:'):
                name = line.replace('ORGANIZER:', '').strip()
                if name:
                    entities.append(EntityData(
                        name=name,
                        entity_type="organizer",
                        context="extracted from event website",
                        confidence=0.85,
                        source="website_extraction"
                    ))
            elif line.startswith('EVENT:'):
                name = line.replace('EVENT:', '').strip()
                if name:
                    entities.append(EntityData(
                        name=name,
                        entity_type="event",
                        context="extracted from event website",
                        confidence=0.8,
                        source="website_extraction"
                    ))
        
        return entities
    
    def _classify_entity_type(self, entity_name: str) -> str:
        """
        Classify entity type based on name patterns and context.
        
        @param entity_name: Name of the entity to classify
        @return: Entity type classification
        """
        name_lower = entity_name.lower()
        
        # Venue indicators
        venue_indicators = [
            'venue', 'theater', 'theatre', 'hall', 'club', 'bar', 'cafe', 
            'center', 'centre', 'arena', 'stadium', 'dome', 'palace',
            'house', 'room', 'space', 'gallery', 'museum'
        ]
        
        # Event/Festival indicators
        event_indicators = [
            'festival', 'fest', 'concert', 'show', 'tour', 'live', 
            'performance', 'gig', 'event', 'night', 'party'
        ]
        
        # Time/Date indicators
        time_indicators = [
            'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
            'january', 'february', 'march', 'april', 'may', 'june',
            'july', 'august', 'september', 'october', 'november', 'december',
            'am', 'pm', 'doors', 'time', 'o\'clock'
        ]
        
        # Price indicators
        price_indicators = ['€', '$', '£', 'price', 'ticket', 'cost', 'fee']
        
        # Check for venue
        if any(indicator in name_lower for indicator in venue_indicators):
            return "venue"
        
        # Check for event
        if any(indicator in name_lower for indicator in event_indicators):
            return "event"
        
        # Check for time/date
        if any(indicator in name_lower for indicator in time_indicators):
            return "datetime"
        
        # Check for price
        if any(indicator in name_lower for indicator in price_indicators):
            return "price"
        
        # Default to performer/entity for anything else
        return "performer"
    
    def _normalize_url(self, url: str) -> str:
        """
        Normalize URL format.
        
        @param url: Raw URL string
        @return: Normalized URL
        """
        url = url.strip()
        
        # Add protocol if missing
        if not url.startswith('http'):
            if url.startswith('www.'):
                url = 'https://' + url
            else:
                url = 'https://' + url
        
        # Remove trailing punctuation
        url = url.rstrip('.,;:!?')
        
        return url
