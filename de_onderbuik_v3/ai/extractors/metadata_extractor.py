"""
Metadata extractor using LangExtract for structured information

This module implements the structured metadata extraction service using
LangExtract to extract grounded, structured information from event posters.

Key Features:
- Schema-based extraction with JSON Schema
- Field-level confidence scores and grounding
- High precision extraction with validation
- Configurable extraction models

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Structured metadata extraction prompt for extracting event details from posters
# Model: extraction task (simple capability)
# Input tokens: ~800-1200 (prompt + schema + image processing)
# Output tokens: ~1000-2000 (structured JSON with groundings)
# Cost per query: ~$0.002-0.005 (vision model costs more)
# Used in: extract() method for structured data extraction with grounding
EXTRACTION_PROMPT_TEMPLATE = """You are an expert at extracting structured information from event posters.

Extract information according to this JSON schema:
{schema}

CRITICAL REQUIREMENTS:
1. Only extract information that is CLEARLY VISIBLE in the image
2. For each extracted field, provide:
   - The exact text snippet you're extracting from
   - A confidence score (0-1) for your extraction
   - The field name and extracted value
3. Use the exact format specified in the schema
4. If a field is not clearly visible, omit it rather than guessing
5. Parse dates into ISO 8601 format (YYYY-MM-DDTHH:mm:ss)
6. Extract ALL participants (artists, speakers, organizers, hosts, etc.) with their roles
7. Identify the city even if only venue name is shown (use your knowledge)
8. For participants, identify their role (artist, speaker, organizer, host, dj, etc.)

Return a JSON object with this structure:
{{
    "extracted_fields": {{
        "field_name": value,
        ...
    }},
    "groundings": [
        {{
            "field_name": "field_name",
            "text_snippet": "exact text from poster",
            "confidence_score": 0.95,
            "extracted_value": value
        }},
        ...
    ]
}}

Remember: High precision is critical. Only extract what you can clearly identify with confidence."""

# User instruction prompt for metadata extraction from poster images
# Model: extraction task (simple capability)
# Input tokens: ~150-200 (instruction text)
# Output tokens: Included in main extraction response above
# Cost per query: Included in main extraction cost above
# Used in: extract() method as user instruction for structured data extraction
METADATA_EXTRACTION_USER_PROMPT = """Extract all event information from this poster according to the schema. For each field, provide the exact text you're extracting from and your confidence level."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import base64
import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import aiohttp
import structlog

from ...core.config.settings import Settings
from ...core.models.extraction import (
    ExtractedMetadata,
    GroundingInfo,
    EventParticipant,
    ParticipantRole
)
from ..config.models import get_model_config_for_task


logger = structlog.get_logger(__name__)


class MetadataExtractor:
    """
    Service for extracting structured metadata from images using LangExtract.
    
    Provides high-precision extraction of event details with grounding
    and confidence scores for each field.
    """
    
    # Default configuration
    MIN_CONFIDENCE = 0.85
    
    def __init__(self, settings: Settings):
        """
        Initialize the metadata extractor.
        
        @param settings: Application settings containing API configuration
        @type settings: Settings
        """
        self.settings = settings
        self.api_key = settings.openrouter_api_key.get_secret_value()
        
        # Get model configuration for simple extraction tasks
        model_config = get_model_config_for_task("extraction")
        self.model = model_config["model"]
        self.temperature = model_config["temperature"]
        self.max_tokens = model_config["max_tokens"]
        
        self.min_confidence = self.MIN_CONFIDENCE
        
        self.logger = logger.bind(
            service="metadata_extractor",
            model=self.model
        )
        
        # Load extraction schema
        schema_path = os.path.join(
            os.path.dirname(__file__),
            "../../core/schemas/extraction_schema.json"
        )
        with open(schema_path, "r") as f:
            self.extraction_schema = json.load(f)
        
        # API configuration
        self.api_url = "https://openrouter.ai/api/v1/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://deonderbuik.nl",
            "X-Title": "De Onderbuik v3 Metadata Extractor",
            "Content-Type": "application/json"
        }
    
    async def extract(self, image_bytes: bytes) -> ExtractedMetadata:
        """
        Extract structured metadata from an image.
        
        @param image_bytes: The image bytes to process
        @type image_bytes: bytes
        @return: Extracted metadata with grounding
        @rtype: ExtractedMetadata
        @raises: Exception if extraction fails
        """
        start_time = time.time()
        
        try:
            self.logger.info(
                "Starting metadata extraction",
                image_size=len(image_bytes)
            )
            
            # Convert image to base64
            image_base64 = base64.b64encode(image_bytes).decode('utf-8')
            
            # Create extraction prompt with schema
            extraction_prompt = self._create_extraction_prompt()
            
            # Prepare the request
            messages = [
                {
                    "role": "system",
                    "content": extraction_prompt
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": METADATA_EXTRACTION_USER_PROMPT
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_base64}"
                            }
                        }
                    ]
                }
            ]
            
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": 2000,
                "response_format": {"type": "json_object"}
            }
            
            # Make the API call
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise Exception(f"API error {response.status}: {error_text}")
                    
                    result = await response.json()
            
            # Parse the extraction result
            if not result.get("choices") or not result["choices"][0].get("message"):
                raise Exception("Invalid API response structure")
            
            content = result["choices"][0]["message"]["content"]
            extracted_data = json.loads(content)
            
            # Process and validate the extraction
            metadata = await self._process_extraction(extracted_data)
            
            # Calculate metrics
            extraction_time_ms = int((time.time() - start_time) * 1000)
            
            self.logger.info(
                "Metadata extraction completed",
                fields_extracted=len([k for k, v in metadata.items() if v is not None]),
                overall_confidence=metadata.get("overall_confidence", 0),
                extraction_time_ms=extraction_time_ms
            )
            
            # Create ExtractedMetadata object
            return ExtractedMetadata(
                city=metadata.get("city"),
                venue_name=metadata.get("venue_name"),
                event_date=metadata.get("event_date"),
                artist_names=metadata.get("artist_names", []),
                event_type=metadata.get("event_type"),
                price_min=metadata.get("price_min"),
                price_max=metadata.get("price_max"),
                language=metadata.get("language"),
                groundings=metadata.get("groundings", []),
                overall_confidence=metadata.get("overall_confidence", 0),
                extraction_model=self.model,
                extraction_time_ms=extraction_time_ms
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to extract metadata",
                error=str(e),
                error_type=type(e).__name__
            )
            raise
    
    def _create_extraction_prompt(self) -> str:
        """
        Create the extraction prompt with schema.
        
        @return: System prompt for extraction
        @rtype: str
        """
        return EXTRACTION_PROMPT_TEMPLATE.format(
            schema=json.dumps(self.extraction_schema, indent=2)
        )
    
    async def _process_extraction(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process and validate the extracted data.
        
        @param extracted_data: Raw extraction from API
        @type extracted_data: Dict[str, Any]
        @return: Processed metadata with groundings
        @rtype: Dict[str, Any]
        """
        processed = {}
        groundings = []
        
        # Get extracted fields
        fields = extracted_data.get("extracted_fields", {})
        raw_groundings = extracted_data.get("groundings", [])
        
        # Process each field
        for field_name, value in fields.items():
            if value is not None:
                # Special processing for certain fields
                if field_name == "event_date":
                    value = self._parse_date(value)
                elif field_name == "artist_names" and isinstance(value, str):
                    value = [value]
                elif field_name == "participants":
                    # Process participants list
                    value = self._process_participants(value)
                elif field_name in ["price_min", "price_max"]:
                    value = self._parse_price(value)
                
                processed[field_name] = value
        
        # Process groundings
        for grounding_data in raw_groundings:
            try:
                grounding = GroundingInfo(
                    field_name=grounding_data.get("field_name", ""),
                    text_snippet=grounding_data.get("text_snippet", ""),
                    confidence_score=grounding_data.get("confidence_score", 0.0)
                )
                
                # Only include high-confidence groundings
                if grounding.confidence_score >= self.min_confidence:
                    groundings.append(grounding)
            except Exception as e:
                self.logger.warning(
                    "Failed to process grounding",
                    error=str(e),
                    grounding_data=grounding_data
                )
        
        # Calculate overall confidence
        if groundings:
            overall_confidence = sum(g.confidence_score for g in groundings) / len(groundings)
        else:
            overall_confidence = 0.0
        
        # Validate required fields
        if not all(k in processed for k in ["city", "venue_name", "event_date"]):
            self.logger.warning(
                "Missing required fields",
                has_city="city" in processed,
                has_venue="venue_name" in processed,
                has_date="event_date" in processed
            )
            
            # Try to infer missing fields if possible
            processed = await self._infer_missing_fields(processed, raw_groundings)
        
        processed["groundings"] = groundings
        processed["overall_confidence"] = overall_confidence
        
        return processed
    
    def _parse_date(self, date_value: Any) -> Optional[datetime]:
        """
        Parse date value into datetime object.
        
        @param date_value: Date value to parse
        @type date_value: Any
        @return: Parsed datetime or None
        @rtype: Optional[datetime]
        """
        if date_value is None:
            return None
        
        if isinstance(date_value, datetime):
            return date_value
        
        if isinstance(date_value, str):
            # Try various date formats
            formats = [
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%d/%m/%Y %H:%M",
                "%d-%m-%Y %H:%M",
                "%B %d, %Y %H:%M",
                "%d %B %Y %H:%M",
                "%Y-%m-%d",
                "%d/%m/%Y",
                "%d-%m-%Y"
            ]
            
            for fmt in formats:
                try:
                    dt = datetime.strptime(date_value.strip(), fmt)
                    # Add timezone if not present
                    if dt.tzinfo is None:
                        import pytz
                        dt = pytz.UTC.localize(dt)
                    return dt
                except:
                    continue
            
            self.logger.warning(
                "Could not parse date",
                date_value=date_value
            )
        
        return None
    
    def _process_participants(self, participants_data: Any) -> List[EventParticipant]:
        """
        Process participants data into EventParticipant objects.
        
        @param participants_data: Raw participants data from extraction
        @type participants_data: Any
        @return: List of EventParticipant objects
        @rtype: List[EventParticipant]
        """
        participants = []
        
        if isinstance(participants_data, list):
            for item in participants_data:
                if isinstance(item, dict) and "name" in item:
                    # Get role, default to "other" if not specified
                    role_str = item.get("role", "other").lower()
                    
                    # Map to ParticipantRole enum
                    try:
                        role = ParticipantRole(role_str)
                    except ValueError:
                        # If role doesn't match enum, use OTHER
                        role = ParticipantRole.OTHER
                    
                    participants.append(
                        EventParticipant(
                            name=item["name"],
                            role=role
                        )
                    )
                elif isinstance(item, str):
                    # If just a string, assume it's an artist for backward compatibility
                    participants.append(
                        EventParticipant(
                            name=item,
                            role=ParticipantRole.ARTIST
                        )
                    )
        elif isinstance(participants_data, str):
            # Single participant as string
            participants.append(
                EventParticipant(
                    name=participants_data,
                    role=ParticipantRole.ARTIST
                )
            )
        
        return participants
    
    def _parse_price(self, price_value: Any) -> Optional[float]:
        """
        Parse price value into float.
        
        @param price_value: Price value to parse
        @type price_value: Any
        @return: Parsed price or None
        @rtype: Optional[float]
        """
        if price_value is None:
            return None
        
        if isinstance(price_value, (int, float)):
            return float(price_value)
        
        if isinstance(price_value, str):
            # Remove currency symbols and parse
            import re
            cleaned = re.sub(r'[€$£¥]', '', price_value)
            cleaned = cleaned.replace(',', '.')
            
            # Check for free/gratis
            if cleaned.lower() in ['free', 'gratis', '0']:
                return 0.0
            
            try:
                return float(cleaned)
            except:
                self.logger.warning(
                    "Could not parse price",
                    price_value=price_value
                )
        
        return None
    
    async def _infer_missing_fields(
        self,
        processed: Dict[str, Any],
        raw_groundings: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Try to infer missing required fields.
        
        @param processed: Processed fields so far
        @type processed: Dict[str, Any]
        @param raw_groundings: Raw grounding data
        @type raw_groundings: List[Dict[str, Any]]
        @return: Processed fields with inferences
        @rtype: Dict[str, Any]
        """
        # If venue is present but city is missing, try to infer city
        if "venue_name" in processed and "city" not in processed:
            venue = processed["venue_name"].lower()
            
            # Common venue-to-city mappings for Netherlands
            venue_city_map = {
                "paradiso": "Amsterdam",
                "melkweg": "Amsterdam",
                "tivoli": "Utrecht",
                "tivolivredenburg": "Utrecht",
                "013": "Tilburg",
                "poppodium 013": "Tilburg",
                "doornroosje": "Nijmegen",
                "vera": "Groningen",
                "patronaat": "Haarlem",
                "luxor": "Arnhem",
                "effenaar": "Eindhoven",
                "hedon": "Zwolle",
                "mezz": "Breda"
            }
            
            for venue_key, city in venue_city_map.items():
                if venue_key in venue:
                    processed["city"] = city
                    self.logger.info(
                        "Inferred city from venue",
                        venue=processed["venue_name"],
                        city=city
                    )
                    break
        
        # If date is missing, check if it's in the groundings
        if "event_date" not in processed:
            for grounding in raw_groundings:
                text = grounding.get("text_snippet", "").lower()
                # Look for date patterns
                import re
                date_pattern = r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}'
                if re.search(date_pattern, text):
                    # Try to extract and parse
                    match = re.search(date_pattern, text)
                    if match:
                        date_str = match.group()
                        parsed_date = self._parse_date(date_str)
                        if parsed_date:
                            processed["event_date"] = parsed_date
                            break
        
        return processed
    
    async def validate_extraction(self, metadata: ExtractedMetadata) -> bool:
        """
        Validate the quality of extraction.
        
        @param metadata: Extracted metadata to validate
        @type metadata: ExtractedMetadata
        @return: True if extraction is valid
        @rtype: bool
        """
        # Check overall confidence
        if metadata.overall_confidence < self.min_confidence:
            self.logger.warning(
                "Low overall confidence",
                confidence=metadata.overall_confidence
            )
            return False
        
        # Check required fields
        if not metadata.has_required_fields():
            self.logger.warning(
                "Missing required fields",
                has_city=metadata.city is not None,
                has_venue=metadata.venue_name is not None,
                has_date=metadata.event_date is not None,
                has_artists=len(metadata.artist_names) > 0
            )
            return False
        
        # Check groundings exist for key fields
        key_fields = ["city", "venue_name", "event_date"]
        for field in key_fields:
            if getattr(metadata, field) is not None:
                grounding = metadata.get_grounding_for_field(field)
                if not grounding:
                    self.logger.warning(
                        "Missing grounding for key field",
                        field=field
                    )
                    # Don't fail validation, just warn
        
        # Check price consistency
        if metadata.price_min is not None and metadata.price_max is not None:
            if metadata.price_min > metadata.price_max:
                self.logger.error(
                    "Invalid price range",
                    price_min=metadata.price_min,
                    price_max=metadata.price_max
                )
                return False
        
        return True
