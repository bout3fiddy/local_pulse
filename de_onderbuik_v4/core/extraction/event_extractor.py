"""
Event Extractor - Extract Event Information from Content

Purpose:
    Specialized extractor for event data from posters and text descriptions.
    Uses OpenRouter provider with proper schema validation and field mapping.

Critical Components:
    - EventExtractor: Main extraction class
    - EventSchema: Pydantic model for validation
    - PatternFallback: Zero-cost regex extraction
    - ResultMapper: Maps to ExtractionResult contract

Navigation Guide:
    1. Start with extract() for main flow
    2. See _extract_with_llm() for API extraction
    3. Check _pattern_fallback() for free extraction
    4. Review _map_to_result() for field mapping

Design Decisions:
    - Separated from query interpretation for clarity
    - Proper ExtractionResult field mapping
    - Pattern fallback for cost optimization
    - Trade-off: Accuracy vs. cost with fallback strategy

Dependencies:
    - Used by: ExtractionWorker
    - Depends on: OpenRouterProvider
    - External: OpenRouter API

Example Usage:
    extractor = EventExtractor()
    result = await extractor.extract(
        content="Jazz Night at Paradiso, March 22, €25",
        mode=ExtractionMode.TEXT_SEMANTIC
    )
"""

import json
import re
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError

from ..contracts.extraction import (
    ContentExtractor,
    ExtractionMode,
    ExtractionResult,
    ExtractionStatus,
)
from ..observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id
from ..providers.openrouter_provider import ModelUnavailableError, OpenRouterProvider


class EventSchema(BaseModel):
    """Schema for event data extraction."""

    event_name: str = Field(..., description="Name or title of the event")
    venue_name: Optional[str] = Field(None, description="Venue or location name")
    venue_address: Optional[str] = Field(None, description="Street address")
    date: Optional[str] = Field(None, description="Date (YYYY-MM-DD)")
    time: Optional[str] = Field(None, description="Start time (HH:MM)")
    end_time: Optional[str] = Field(None, description="End time (HH:MM)")
    price: Optional[float] = Field(None, description="Ticket price in euros")
    price_range: Optional[str] = Field(None, description="Price range if multiple")
    artists: list[str] = Field(default_factory=list, description="Performing artists")
    genre: Optional[str] = Field(None, description="Event genre/category")
    description: Optional[str] = Field(None, description="Event description")
    age_restriction: Optional[str] = Field(None, description="Age restrictions")
    ticket_url: Optional[str] = Field(None, description="Ticket purchase URL")


class EventExtractor(ContentExtractor):
    """
    Extracts event information from posters and text.

    Focused solely on event extraction, not query interpretation.
    """

    def __init__(self):
        """Initialize event extractor."""
        self.logger = get_rich_logger(__name__)
        self.provider = OpenRouterProvider()

    async def extract(
        self,
        content: str,
        mode: ExtractionMode,
        correlation_id: str = ""
    ) -> ExtractionResult:
        """
        Extract event information from content.

        @param content: Text or poster content
        @param mode: Extraction mode
        @param correlation_id: Request correlation ID
        @return: Properly mapped ExtractionResult
        """
        start_time = datetime.now()
        
        self.logger.info(
            "🎯 EventExtractor.extract() called",
            extra={
                "correlation_id": correlation_id,
                "mode": mode.value,
                "content_type": "image" if mode == ExtractionMode.POSTER_VISION else "text",
                "content_size": len(str(content)),
                "content_preview": str(content)[:100] + "..." if len(str(content)) > 100 else str(content)
            }
        )

        try:
            self.logger.info("🤖 Attempting LLM extraction...")
            # Try LLM extraction first
            result = await self._extract_with_llm(content, mode)
            
            self.logger.info(
                "✅ LLM extraction successful",
                extra={
                    "correlation_id": correlation_id,
                    "confidence": result.confidence,
                    "model_used": result.model_used
                }
            )

        except ModelUnavailableError as e:
            # Fallback to pattern extraction
            self.logger.warning(
                "⚠️ LLM unavailable, using pattern fallback",
                extra={
                    "correlation_id": correlation_id,
                    "error": str(e),
                    "fallback_reason": "model_unavailable"
                }
            )
            result = self._pattern_fallback(content)

        except Exception as e:
            # Log error and use pattern fallback
            self.logger.error(
                f"❌ LLM extraction failed: {e}",
                extra={
                    "correlation_id": correlation_id, 
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "fallback_reason": "extraction_error"
                }
            )
            result = self._pattern_fallback(content)

        # Add timing
        processing_time = (datetime.now() - start_time).total_seconds() * 1000
        result.processing_time_ms = processing_time
        
        self.logger.info(
            "🏁 EventExtractor.extract() completed",
            extra={
                "correlation_id": correlation_id,
                "processing_time_ms": processing_time,
                "final_confidence": result.confidence,
                "final_status": result.status.value,
                "extracted_event_name": result.event_name,
                "extracted_venue_name": result.venue_name
            }
        )

        return result

    async def _extract_with_llm(self, content: str, mode: ExtractionMode) -> ExtractionResult:
        """
        Extract using OpenRouter LLM.

        @param content: Content to extract from
        @param mode: Extraction mode
        @return: Extraction result
        """
        # Build extraction prompt
        system_prompt = f"""
        Extract event information from the text and return as JSON.
        Schema: {json.dumps(EventSchema.model_json_schema(), indent=2)}

        Return ONLY valid JSON matching the schema.
        If a field is not found, use null.
        """

        # Determine model type
        model_type = "vision" if mode == ExtractionMode.POSTER_VISION else "text"

        # Call LLM
        response = await self.provider.call_llm(
            prompt=content,
            model_type=model_type,
            system_prompt=system_prompt,
            response_format="json"
        )

        # Parse response
        try:
            extracted_json = json.loads(response["content"])
            event_data = EventSchema(**extracted_json)

        except (json.JSONDecodeError, ValidationError) as e:
            self.logger.error(f"Failed to parse LLM response: {e}")
            # Try to extract what we can
            event_data = self._parse_partial(response["content"])

        # Map to ExtractionResult
        return self._map_to_result(
            event_data,
            confidence=0.9,
            model_used=response["model"],
            cost=self._estimate_cost(response)
        )

    def _pattern_fallback(self, content: str) -> ExtractionResult:
        """
        Fallback pattern-based extraction.

        @param content: Text to extract from
        @return: Extraction result with lower confidence
        """
        patterns = {
            "date": [
                r'(\d{4})[-/](\d{1,2})[-/](\d{1,2})',
                r'(\d{1,2})[-/](\d{1,2})[-/](\d{4})',
                r'(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})',
            ],
            "time": [
                r'(\d{1,2}):(\d{2})',
                r'(\d{1,2})\s?(am|pm)',
            ],
            "price": [
                r'[€$]\s?(\d+(?:[.,]\d{2})?)',
                r'(\d+(?:[.,]\d{2})?)\s?(?:euro|euros|dollar)',
            ],
            "venue": [
                r'(?:at|@|in)\s+([A-Z][A-Za-z\s&\',-]+?)(?:[,\.\n]|$)',
            ]
        }

        extracted = {}

        # Extract patterns
        for field, field_patterns in patterns.items():
            for pattern in field_patterns:
                match = re.search(pattern, content, re.IGNORECASE)
                if match:
                    extracted[field] = match.group()
                    break

        # Create minimal event data
        event_data = EventSchema(
            event_name=extracted.get("venue", "Event"),  # Fallback name
            venue_name=extracted.get("venue"),
            date=extracted.get("date"),
            time=extracted.get("time"),
            price=self._parse_price(extracted.get("price"))
        )

        return self._map_to_result(
            event_data,
            confidence=0.5,  # Lower confidence for pattern extraction
            model_used="pattern_fallback",
            cost=0.0
        )

    def _map_to_result(
        self,
        event_data: EventSchema,
        confidence: float,
        model_used: str,
        cost: float
    ) -> ExtractionResult:
        """
        Map EventSchema to ExtractionResult with proper field mapping.

        CRITICAL: This fixes the field mapping issue!

        @param event_data: Extracted event data
        @param confidence: Extraction confidence
        @param model_used: Model identifier
        @param cost: Extraction cost
        @return: Properly mapped ExtractionResult
        """
        # Create narrative for semantic search
        narrative_parts = []
        if event_data.event_name:
            narrative_parts.append(event_data.event_name)
        if event_data.description:
            narrative_parts.append(event_data.description)
        if event_data.venue_name:
            narrative_parts.append(f"at {event_data.venue_name}")
        if event_data.date:
            narrative_parts.append(f"on {event_data.date}")
        if event_data.artists:
            narrative_parts.append(f"featuring {', '.join(event_data.artists)}")

        narrative = " ".join(narrative_parts)

        # Create result with BOTH direct fields AND event_data dict
        # This ensures compatibility with both old and new code
        result = ExtractionResult(
            # Direct fields for backward compatibility
            event_name=event_data.event_name,
            venue_name=event_data.venue_name,
            date=event_data.date,
            time=event_data.time,
            description=event_data.description,

            # Narrative for search
            narrative=narrative,

            # Full data in event_data dict
            event_data={
                "event_name": event_data.event_name,
                "venue_name": event_data.venue_name,
                "venue_address": event_data.venue_address,
                "date": event_data.date,
                "time": event_data.time,
                "end_time": event_data.end_time,
                "price": event_data.price,
                "price_range": event_data.price_range,
                "artists": event_data.artists,
                "genre": event_data.genre,
                "description": event_data.description,
                "age_restriction": event_data.age_restriction,
                "ticket_url": event_data.ticket_url
            },

            # Metadata
            status=(
                ExtractionStatus.SUCCESS if confidence > 0.7
                else ExtractionStatus.PARTIAL_SUCCESS
            ),
            confidence=confidence,
            model_used=model_used,
            estimated_cost_usd=cost,

            # Search strings for enrichment
            search_strings=self._generate_search_strings(event_data)
        )

        return result

    def _generate_search_strings(self, event_data: EventSchema) -> dict[str, dict[str, Any]]:
        """Generate search strings for enrichment."""
        venue_name = event_data.venue_name or ""
        event_name = event_data.event_name or ""
        primary_artist = event_data.artists[0] if event_data.artists else ""

        return {
            "venue": {
                "primary": venue_name,
                "alternates": [event_name, primary_artist][:2]
            },
            "event": {
                "primary": event_name,
                "alternates": [venue_name, primary_artist][:2]
            },
            "entity": {
                "primary": primary_artist or event_name,
                "alternates": [venue_name, event_name][:2]
            }
        }

    def _parse_price(self, price_str: Optional[str]) -> Optional[float]:
        """Parse price from string."""
        if not price_str:
            return None

        # Remove currency symbols and extract number
        price_str = re.sub(r'[€$£]', '', price_str).strip()
        try:
            return float(price_str.replace(',', '.'))
        except ValueError:
            return None

    def _parse_partial(self, content: str) -> EventSchema:
        """Try to parse partial data from malformed JSON."""
        # Attempt basic extraction from content
        # This is a last resort when LLM returns invalid JSON

        event_name = "Event"  # Default

        # Try to find something that looks like an event name
        if '"event_name"' in content:
            match = re.search(r'"event_name"\s*:\s*"([^"]+)"', content)
            if match:
                event_name = match.group(1)

        return EventSchema(event_name=event_name)

    def _estimate_cost(self, response: dict[str, Any]) -> float:
        """Estimate cost from response."""
        usage = response.get("usage", {})
        total_tokens = usage.get("total_tokens", 0)
        # Rough estimate - actual cost tracking is in provider
        return (total_tokens / 1000) * 0.001

    async def health_check(self) -> dict[str, str]:
        """Check extractor health."""
        provider_stats = self.provider.get_stats()
        return {
            "event_extractor": "healthy",
            "provider": (
                "healthy" if provider_stats["circuit_breaker_state"] == "closed"
                else "degraded"
            ),
            "total_cost_usd": str(provider_stats["total_cost_usd"])
        }
