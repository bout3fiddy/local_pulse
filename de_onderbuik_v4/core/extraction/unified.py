"""
Unified Extractor - Single Source of Event Data Extraction

Purpose:
    Provides consistent extraction using direct OpenRouter/LLM calls for
    structured information extraction from text and images.
    Handles both Event Organizer uploads and Event Seeker queries.

Critical Components:
    - UnifiedExtractor: Main orchestrator using OpenRouter API
    - PatternExtractor: Zero-cost regex-based extraction (fallback)
    - EventSchema: Pydantic schema for event data validation
    - QuerySchema: Schema for search query understanding

Navigation Guide:
    1. Schema definitions (lines 50-150)
    2. extract() main method (lines 200-300)
    3. extract_event() for organizer uploads (lines 301-400)
    4. extract_query() for seeker searches (lines 401-500)

Design Decisions:
    - Direct OpenRouter API for structured extraction with JSON mode
    - Pydantic schema validation ensures type safety and data quality
    - Cost-optimized with pattern extraction fallback
    - Supports multiple models via OpenRouter (Gemini, GPT, Claude)

Dependencies:
    - aiohttp: For OpenRouter API calls
    - pydantic: Schema validation and type safety
    - External: OpenRouter API (Gemini 2.0 Flash preferred)

Example Usage:
    extractor = UnifiedExtractor()
    
    # For Event Organizer (poster upload)
    event_result = await extractor.extract_event(
        "Jazz Night at Paradiso, March 22, 21:00, €25"
    )
    
    # For Event Seeker (search query)
    query_result = await extractor.extract_query(
        "Looking for jazz concerts this weekend under 30 euros"
    )

Performance Notes:
    - Pattern extraction: <10ms (FREE)
    - OpenRouter with Gemini: 200-500ms ($0.001/call avg)
    - Full extraction with narrative: 500-1000ms ($0.005/call avg)
"""

import os
import re
import time
import asyncio
from typing import Optional, Dict, List, Any, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum

import aiohttp
import json
from pydantic import BaseModel, Field, validator

from ..contracts.extraction import (
    ExtractionResult,
    ExtractionMode,
    ExtractionStatus,
    ContentExtractor
)
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)


# ============================================================================
# EXCEPTIONS
# ============================================================================

class ExtractionError(Exception):
    """Base exception for extraction failures."""
    pass

class PatternExtractionError(ExtractionError):
    """Failed to extract using patterns."""
    pass

class LLMExtractionError(ExtractionError):
    """LLM extraction failed or timed out."""
    pass


# ============================================================================
# SCHEMAS - Define structured data models for extraction
# ============================================================================

@dataclass
class ExampleData:
    """Container for extraction examples to improve LLM quality."""
    text: str
    schema: type[BaseModel]
    output: BaseModel

class EventSchema(BaseModel):
    """
    Schema for event data extraction from posters/text.
    Used by Event Organizers uploading content.
    """
    
    event_name: str = Field(
        ...,
        description="Name or title of the event"
    )
    
    venue_name: Optional[str] = Field(
        None,
        description="Venue or location name where event takes place"
    )
    
    venue_address: Optional[str] = Field(
        None,
        description="Street address of the venue"
    )
    
    date: Optional[str] = Field(
        None,
        description="Date of the event (YYYY-MM-DD format)"
    )
    
    time: Optional[str] = Field(
        None,
        description="Start time of the event (HH:MM format)"
    )
    
    end_time: Optional[str] = Field(
        None,
        description="End time of the event (HH:MM format)"
    )
    
    price: Optional[float] = Field(
        None,
        description="Ticket price in euros"
    )
    
    price_range: Optional[str] = Field(
        None,
        description="Price range if multiple tiers (e.g., '15-25')"
    )
    
    artists: Optional[List[str]] = Field(
        default_factory=list,
        description="List of performing artists or speakers"
    )
    
    genre: Optional[str] = Field(
        None,
        description="Genre or category of event (jazz, techno, theatre, etc.)"
    )
    
    description: Optional[str] = Field(
        None,
        description="Brief description of the event"
    )
    
    age_restriction: Optional[str] = Field(
        None,
        description="Age restrictions (e.g., '18+', 'all ages')"
    )
    
    ticket_url: Optional[str] = Field(
        None,
        description="URL for ticket purchase"
    )


class SearchQuerySchema(BaseModel):
    """
    Schema for understanding Event Seeker search queries.
    Extracts intent, filters, and preferences.
    """
    
    intent: str = Field(
        ...,
        description="What the user is looking for (e.g., 'find events', 'get details')"
    )
    
    event_type: Optional[str] = Field(
        None,
        description="Type of event sought (concert, theatre, exhibition, etc.)"
    )
    
    genre_preference: Optional[str] = Field(
        None,
        description="Music genre or event category preference"
    )
    
    date_filter: Optional[str] = Field(
        None,
        description="Date constraint (tonight, tomorrow, this weekend, specific date)"
    )
    
    location_filter: Optional[str] = Field(
        None,
        description="Location or venue preference"
    )
    
    price_limit: Optional[float] = Field(
        None,
        description="Maximum price willing to pay"
    )
    
    time_preference: Optional[str] = Field(
        None,
        description="Preferred time (evening, afternoon, late night)"
    )
    
    group_size: Optional[int] = Field(
        None,
        description="Number of people attending"
    )
    
    accessibility_needs: Optional[bool] = Field(
        None,
        description="Whether accessibility is required"
    )
    
    mood: Optional[str] = Field(
        None,
        description="Mood or vibe sought (relaxed, energetic, romantic, etc.)"
    )


# ============================================================================
# PATTERN EXTRACTOR - Fallback for simple cases
# ============================================================================

class PatternExtractor:
    """High-performance regex-based extraction as fallback."""
    
    def __init__(self):
        self.date_patterns = [
            r'(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{2,4}))?',
            r'(\d{1,2})[\s\-/](\w{3,9})[\s\-/]?(\d{2,4})?',
            r'(\d{4})[\-/](\d{1,2})[\-/](\d{1,2})',
            r'(tonight|tomorrow|today|this\s+weekend|morgen|vanavond)',
        ]
        
        self.price_patterns = [
            r'[€$£]\s?(\d+(?:[.,]\d{2})?)',
            r'(\d+(?:[.,]\d{2})?)\s?(?:euro|euros|dollar|dollars|gbp)',
        ]
        
        self.time_patterns = [
            r'(\d{1,2}):(\d{2})',
            r'(\d{1,2})\s?(am|pm|uur)',
        ]
    
    def extract(self, text: str) -> Dict[str, Any]:
        """Quick pattern extraction for common fields."""
        start_time = time.time()
        
        results = {
            'dates': [],
            'times': [],
            'prices': [],
            'venues': [],
            'confidence': 0.0,
            'extraction_time_ms': 0.0
        }
        
        if not text:
            return results
        
        # Extract dates
        for pattern in self.date_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                date_info = {
                    'raw': match.group(),
                    'type': 'relative' if any(rel in match.group().lower() 
                                            for rel in ['tonight', 'tomorrow', 'morgen', 'vanavond']) 
                                          else 'explicit'
                }
                results['dates'].append(date_info)
        
        # Extract prices
        for pattern in self.price_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                results['prices'].append(match.group())
        
        # Also check for "free" events
        if re.search(r'\bfree\b', text, re.IGNORECASE):
            results['prices'].append('free')
        
        # Extract times
        for pattern in self.time_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                results['times'].append(match.group())
        
        # Extract venues (simple pattern)
        venue_patterns = [
            r'(?:at|@|in)\s+([A-Z][A-Za-z\s&\',-]+?)(?:[,\.\n]|$)',
        ]
        for pattern in venue_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                venue = match.group(1).strip()
                if len(venue) > 2:  # Filter out too short matches
                    results['venues'].append(venue)
        
        # Calculate confidence
        fields_found = sum(1 for v in [results['dates'], results['times'], 
                                       results['prices'], results['venues']] if v)
        results['confidence'] = min(fields_found / 4.0, 1.0)
        
        results['extraction_time_ms'] = (time.time() - start_time) * 1000
        
        return results


# ============================================================================
# UNIFIED LANGEXTRACT EXTRACTOR
# ============================================================================

class UnifiedExtractor(ContentExtractor):
    """
    Unified extraction using Google's LangExtract library.
    Handles both Event Organizer uploads and Event Seeker queries.
    """
    
    def __init__(self, use_local_model: bool = False):
        """
        Initialize extractor with LangExtract.
        
        @param use_local_model: Use Ollama for local inference (FREE)
        """
        self.logger = logger
        self.pattern_extractor = PatternExtractor()
        self.use_local_model = use_local_model
        
        # Set up API configuration
        self.api_key = os.environ.get('OPENROUTER_API_KEY', '')
        self.base_url = "https://openrouter.ai/api/v1/chat/completions"
        
        # Configure models based on preference
        if use_local_model:
            # Use Ollama for FREE local inference
            self.multimodal_model_id = "gemma2:2b"
            self.model_url = "http://localhost:11434"
            logger.info("Using Ollama local model (FREE)")
        else:
            # Use single Gemini multimodal model via OpenRouter API
            self.multimodal_model_id = os.environ.get('MULTIMODAL_MODEL', 'google/gemini-2.5-flash-lite')
            logger.info(f"Using multimodal model: {self.multimodal_model_id}")
        
        # Cache for extraction examples (improves quality)
        self.event_examples = self._load_event_examples()
        self.query_examples = self._load_query_examples()
    
    def _load_event_examples(self) -> List[ExampleData]:
        """Load examples for event extraction."""
        return [
            ExampleData(
                text="Jazz Night at Paradiso, Saturday March 22, doors 20:30, show 21:00. Tickets €25 advance, €30 door",
                schema=EventSchema,
                output=EventSchema(
                    event_name="Jazz Night",
                    venue_name="Paradiso",
                    date="2024-03-22",
                    time="21:00",
                    price=25,
                    price_range="25-30"
                )
            ),
            ExampleData(
                text="The Artvark Saxophone Quartet performs at TivoliVredenburg. April 5th, 8PM. Student €15, Regular €28",
                schema=EventSchema,
                output=EventSchema(
                    event_name="Artvark Saxophone Quartet",
                    venue_name="TivoliVredenburg",
                    date="2024-04-05",
                    time="20:00",
                    price=28,
                    price_range="15-28",
                    artists=["Artvark Saxophone Quartet"]
                )
            )
        ]
    
    def _load_query_examples(self) -> List[ExampleData]:
        """Load examples for query understanding."""
        return [
            ExampleData(
                text="Looking for jazz concerts this weekend under 30 euros",
                schema=SearchQuerySchema,
                output=SearchQuerySchema(
                    intent="find events",
                    event_type="concert",
                    genre_preference="jazz",
                    date_filter="this weekend",
                    price_limit=30
                )
            ),
            ExampleData(
                text="What's on tonight in Utrecht? Something relaxed",
                schema=SearchQuerySchema,
                output=SearchQuerySchema(
                    intent="find events",
                    date_filter="tonight",
                    location_filter="Utrecht",
                    mood="relaxed"
                )
            )
        ]
    
    async def extract(
        self,
        content: Union[str, bytes],
        mode: ExtractionMode,
        correlation_id: str = ""
    ) -> ExtractionResult:
        """
        Main extraction method routing to appropriate handler.
        
        @param content: Content to extract from
        @param mode: Extraction mode
        @param correlation_id: Request correlation ID
        @return: Extraction result
        """
        start_time = time.time()
        
        # Convert bytes to string if needed
        if isinstance(content, bytes):
            content = content.decode('utf-8')
        
        try:
            # Route based on mode
            if mode == ExtractionMode.TEXT_SEMANTIC:
                # Could be either organizer upload or seeker query
                if self._is_event_description(content):
                    result = await self.extract_event(content)
                else:
                    result = await self.extract_query(content)
            
            elif mode == ExtractionMode.POSTER_VISION:
                # Event organizer uploading poster
                result = await self.extract_event(content)
            
            else:  # CHAT_CONTEXT
                # Conversation context - understand intent
                result = await self.extract_query(content)
            
            result.processing_time_ms = (time.time() - start_time) * 1000
            result.status = ExtractionStatus.SUCCESS
            
            return result
            
        except Exception as e:
            self.logger.error(
                f"Extraction failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            
            # Fallback to pattern extraction
            pattern_results = self.pattern_extractor.extract(content)
            
            result = ExtractionResult()
            # Map pattern results to event_data
            result.event_data = {
                'venue_name': pattern_results.get('venues', [''])[0] if pattern_results.get('venues') else None,
                'date': pattern_results.get('dates', [{}])[0].get('raw') if pattern_results.get('dates') else None,
                'time': pattern_results.get('times', [''])[0] if pattern_results.get('times') else None,
                'price': pattern_results.get('prices', [''])[0] if pattern_results.get('prices') else None
            }
            result.confidence = pattern_results.get('confidence', 0.3)
            result.status = ExtractionStatus.PARTIAL_SUCCESS
            result.processing_time_ms = (time.time() - start_time) * 1000
            
            return result
    
    async def health_check(self) -> Dict[str, str]:
        """
        Check if the extractor service is healthy.
        
        @return: Health status of components
        """
        health = {}
        
        # Check pattern extractor
        try:
            test_text = "Test event on 2024-03-22"
            result = self.pattern_extractor.extract(test_text)
            health['pattern_extractor'] = 'healthy'
        except Exception as e:
            health['pattern_extractor'] = f'unhealthy: {e}'
        
        # Check API availability (circuit breaker)
        health['circuit_breaker'] = 'closed'  # Default to closed (healthy)
        
        # Cache status
        health['cache_size'] = '0'  # No cache implemented yet
        
        return health
    
    async def extract_event(self, content: str) -> ExtractionResult:
        """
        Extract event information from organizer content.
        Uses OpenRouter API with EventSchema.
        
        @param content: Event description or poster text
        @return: Extracted event data
        """
        try:
            # Use OpenRouter with schema-based extraction
            event_data = await self._extract_with_schema(
                content=content,
                schema=EventSchema,
                examples=self.event_examples
            )
            
            # Convert to our result format
            result = ExtractionResult()
            
            if event_data:
                
                result.event_data = {
                    'event_name': event_data.get('event_name'),
                    'venue_name': event_data.get('venue_name'),
                    'venue_address': event_data.get('venue_address'),
                    'date': event_data.get('date'),
                    'time': event_data.get('time'),
                    'end_time': event_data.get('end_time'),
                    'price': event_data.get('price'),
                    'price_range': event_data.get('price_range'),
                    'artists': event_data.get('artists', []),
                    'genre': event_data.get('genre'),
                    'description': event_data.get('description'),
                    'age_restriction': event_data.get('age_restriction'),
                    'ticket_url': event_data.get('ticket_url')
                }
                
                # Calculate confidence based on how many fields were extracted
                filled_fields = sum(1 for v in result.event_data.values() if v)
                total_fields = len(result.event_data)
                result.confidence = filled_fields / total_fields
                
                # Generate narrative
                result.narrative = self._create_event_narrative(result.event_data)
            
            else:
                result.confidence = 0.0
                result.event_data = {}
            
            result.model_used = self.multimodal_model_id
            result.estimated_cost_usd = 0.001  # OpenRouter with Gemini 2.0 Flash
            
            # Populate candidate search strings for downstream enrichment
            try:
                event_name = (result.event_data or {}).get('event_name') or ''
                venue_name = (result.event_data or {}).get('venue_name') or ''
                artists = (result.event_data or {}).get('artists') or []
                primary_artist = artists[0] if isinstance(artists, list) and artists else ''

                def _clean(s: str) -> str:
                    s = (s or '').strip()
                    s = re.sub(r"\s+", " ", s)
                    s = re.sub(r"[\u2600-\u27BF]", "", s)  # remove common emoji range
                    return s[:128]

                event_primary = _clean(event_name)
                venue_primary = _clean(venue_name)
                entity_primary = _clean(primary_artist or event_name or venue_name)

                result.search_strings = {
                    "event": {"primary": event_primary, "alternates": [a for a in [_clean(primary_artist), _clean(venue_name)] if a and a != event_primary][:2]},
                    "venue": {"primary": venue_primary, "alternates": [a for a in [_clean(event_name), _clean(primary_artist)] if a and a != venue_primary][:2]},
                    "entity": {"primary": entity_primary, "alternates": [a for a in [_clean(event_name), _clean(venue_name)] if a and a != entity_primary][:2]}
                }
            except Exception:
                # Non-blocking; leave search_strings empty on failure
                result.search_strings = result.search_strings or {}
            
            return result
            
        except Exception as e:
            self.logger.error(f"Event extraction failed: {e}")
            raise
    
    async def extract_query(self, content: str) -> ExtractionResult:
        """
        Extract search intent from Event Seeker queries.
        Uses OpenRouter API with SearchQuerySchema.
        
        @param content: User's search query
        @return: Extracted query parameters
        """
        try:
            # Use OpenRouter with query schema
            query_data = await self._extract_with_schema(
                content=content,
                schema=SearchQuerySchema,
                examples=self.query_examples
            )
            
            result = ExtractionResult()
            
            if query_data:
                
                # Store as search filters
                result.search_filters = {
                    'intent': query_data.get('intent'),
                    'event_type': query_data.get('event_type'),
                    'genre': query_data.get('genre_preference'),
                    'date': query_data.get('date_filter'),
                    'location': query_data.get('location_filter'),
                    'max_price': query_data.get('price_limit'),
                    'time': query_data.get('time_preference'),
                    'group_size': query_data.get('group_size'),
                    'accessible': query_data.get('accessibility_needs'),
                    'mood': query_data.get('mood')
                }
                
                # Remove None values
                result.search_filters = {k: v for k, v in result.search_filters.items() if v is not None}
                
                result.confidence = 0.9  # High confidence for structured extraction
                
                # Create semantic query for vector search
                result.semantic_query = self._build_semantic_query(result.search_filters)
            
            else:
                result.search_filters = {}
                result.confidence = 0.0
            
            result.model_used = self.multimodal_model_id
            result.estimated_cost_usd = 0.0005  # OpenRouter query extraction
            
            return result
            
        except Exception as e:
            self.logger.error(f"Query extraction failed: {e}")
            raise
    
    async def _extract_with_schema(self, content: str, schema: type[BaseModel], examples: List[Dict] = None) -> Dict[str, Any]:
        """
        Extract structured data using OpenRouter API directly.
        
        @param content: Text content to extract from
        @param schema: Pydantic schema to extract data into
        @param examples: Optional examples for few-shot learning
        @return: Dictionary of extracted data matching schema
        """
        # Build prompt with schema
        system_prompt = f"""
        Extract information from the text according to this schema:
        {json.dumps(schema.model_json_schema(), indent=2)}
        
        Return ONLY valid JSON matching the schema.
        """
        
        # Add examples if provided
        if examples:
            system_prompt += "\n\nExamples:\n"
            for ex in examples[:3]:  # Limit to 3 examples
                if isinstance(ex, dict) and 'input' in ex and 'output' in ex:
                    system_prompt += f"Input: {ex['input']}\n"
                    system_prompt += f"Output: {json.dumps(ex['output'])}\n\n"
        
        # Make API call
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.multimodal_model_id,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content}
                ],
                "temperature": 0.1,  # Low temperature for consistency
                "response_format": {"type": "json_object"}  # Force JSON output
            }
            
            try:
                async with session.post(
                    self.base_url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    result = await response.json()
                    
                    if 'error' in result:
                        raise LLMExtractionError(f"OpenRouter API error: {result['error']}")
                    
                    # Extract JSON from response
                    json_str = result['choices'][0]['message']['content']
                    extracted_data = json.loads(json_str)
                    
                    # Validate with Pydantic
                    validated = schema(**extracted_data)
                    return validated.model_dump()
                    
            except aiohttp.ClientError as e:
                raise LLMExtractionError(f"Network error calling OpenRouter: {e}")
            except json.JSONDecodeError as e:
                raise LLMExtractionError(f"Invalid JSON response from OpenRouter: {e}")
            except Exception as e:
                raise LLMExtractionError(f"Extraction failed: {e}")
    
    def _is_event_description(self, text: str) -> bool:
        """
        Determine if text describes an event (organizer) or searches for one (seeker).
        """
        # Event descriptions tend to have specific details
        event_indicators = [
            r'\d{1,2}:\d{2}',  # Specific times
            r'[€$]\d+',  # Prices
            r'doors?\s+(?:open|at)',  # Door times
            r'tickets?\s+(?:available|at)',  # Ticket info
            r'featuring',  # Entity listings
            r'presents',  # Presentation format
        ]
        
        # Search queries tend to have questions or preferences
        search_indicators = [
            r'\?',  # Questions
            r'looking for',
            r'what\'?s on',
            r'any events?',
            r'something',
            r'under\s+[€$]?\d+',  # Price limits
            r'around\s+\d+',  # Approximate times
        ]
        
        event_score = sum(1 for pattern in event_indicators if re.search(pattern, text, re.I))
        search_score = sum(1 for pattern in search_indicators if re.search(pattern, text, re.I))
        
        return event_score > search_score
    
    def _create_event_narrative(self, event_data: Dict) -> str:
        """Create searchable narrative from event data."""
        parts = []
        
        if event_data.get('event_name'):
            parts.append(event_data['event_name'])
        
        if event_data.get('description'):
            parts.append(event_data['description'])
        
        if event_data.get('venue_name'):
            parts.append(f"at {event_data['venue_name']}")
        
        if event_data.get('date'):
            parts.append(f"on {event_data['date']}")
        
        if event_data.get('time'):
            parts.append(f"starting at {event_data['time']}")
        
        if event_data.get('artists'):
            artists_str = ", ".join(event_data['artists'])
            parts.append(f"featuring {artists_str}")
        
        if event_data.get('genre'):
            parts.append(f"Genre: {event_data['genre']}")
        
        if event_data.get('price'):
            parts.append(f"Tickets from €{event_data['price']}")
        
        return " ".join(parts)
    
    def _build_semantic_query(self, filters: Dict) -> str:
        """Build semantic search query from extracted filters."""
        parts = []
        
        if filters.get('event_type'):
            parts.append(filters['event_type'])
        
        if filters.get('genre'):
            parts.append(filters['genre'])
        
        if filters.get('date'):
            parts.append(filters['date'])
        
        if filters.get('location'):
            parts.append(f"in {filters['location']}")
        
        if filters.get('mood'):
            parts.append(filters['mood'])
        
        return " ".join(parts) if parts else "events"
