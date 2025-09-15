"""
Query Interpreter - Understand Search Queries

Purpose:
    Interprets user search queries to extract intent and filters.
    Separated from event extraction for single responsibility.

Critical Components:
    - QueryInterpreter: Main interpretation class
    - SearchQuerySchema: Query structure validation
    - IntentClassifier: Determines query intent
    - FilterExtractor: Extracts search filters

Navigation Guide:
    1. interpret() - Main entry point
    2. _classify_intent() - Determine query type
    3. _extract_filters() - Extract search parameters
    4. _build_semantic_query() - Create search query

Design Decisions:
    - Separated from event extraction
    - Focus on search intent understanding
    - Low latency for search queries
    - Trade-off: Simplicity over complex NLU

Dependencies:
    - Used by: Search components
    - Depends on: OpenRouterProvider
    - External: OpenRouter API

Example Usage:
    interpreter = QueryInterpreter()
    result = await interpreter.interpret(
        "Looking for jazz concerts this weekend under 30 euros"
    )
"""

import json
import re
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from ..contracts.extraction import ExtractionResult, ExtractionStatus
from ..observability.structured_logger import get_logger
from ..providers.openrouter_provider import ModelUnavailableError, OpenRouterProvider


class SearchQuerySchema(BaseModel):
    """Schema for search query interpretation."""

    intent: str = Field(..., description="Search intent (find_events, get_info, compare)")
    event_type: Optional[str] = Field(None, description="Type of event (concert, theater, etc)")
    genre: Optional[str] = Field(None, description="Music/art genre")
    location: Optional[str] = Field(None, description="Venue or area")
    date_range: Optional[str] = Field(None, description="When (today, weekend, next week)")
    price_max: Optional[float] = Field(None, description="Maximum price")
    price_min: Optional[float] = Field(None, description="Minimum price")
    keywords: list[str] = Field(default_factory=list, description="Key search terms")
    semantic_query: str = Field(..., description="Natural language search query")


class QueryInterpreter:
    """
    Interprets user search queries for event discovery.

    Focuses on understanding search intent rather than event extraction.
    """

    def __init__(self):
        """Initialize query interpreter."""
        self.logger = get_logger(__name__)
        self.provider = OpenRouterProvider()

    async def interpret(
        self,
        query: str,
        correlation_id: str = ""
    ) -> ExtractionResult:
        """
        Interpret user search query.

        @param query: User search query
        @param correlation_id: Request correlation ID
        @return: Interpreted query as ExtractionResult
        """
        start_time = datetime.now()

        try:
            # Try LLM interpretation first
            result = await self._interpret_with_llm(query)

        except ModelUnavailableError:
            # Fallback to pattern interpretation
            self.logger.warning(
                "LLM unavailable, using pattern fallback",
                extra={"correlation_id": correlation_id}
            )
            result = self._pattern_interpretation(query)

        except Exception as e:
            # Log error and use pattern fallback
            self.logger.error(
                f"Query interpretation failed: {e}",
                extra={"correlation_id": correlation_id, "error": str(e)}
            )
            result = self._pattern_interpretation(query)

        # Add timing
        result.processing_time_ms = (datetime.now() - start_time).total_seconds() * 1000

        return result

    async def _interpret_with_llm(self, query: str) -> ExtractionResult:
        """
        Interpret query using OpenRouter LLM.

        @param query: Query to interpret
        @return: Interpretation result
        """
        # Build interpretation prompt
        system_prompt = f"""
        Interpret this search query for events and return as JSON.
        Schema: {json.dumps(SearchQuerySchema.model_json_schema(), indent=2)}

        Extract search intent, filters, and create a semantic query.
        Return ONLY valid JSON matching the schema.
        """

        # Call LLM
        response = await self.provider.call_llm(
            prompt=query,
            model_type="query",
            system_prompt=system_prompt,
            response_format="json"
        )

        # Parse response
        try:
            interpreted_json = json.loads(response["content"])
            query_data = SearchQuerySchema(**interpreted_json)

        except Exception as e:
            self.logger.error(f"Failed to parse LLM response: {e}")
            # Create basic interpretation
            query_data = SearchQuerySchema(
                intent="find_events",
                semantic_query=query,
                keywords=self._extract_keywords(query)
            )

        # Map to ExtractionResult
        return self._map_to_result(
            query_data,
            confidence=0.9,
            model_used=response["model"],
            cost=self._estimate_cost(response)
        )

    def _pattern_interpretation(self, query: str) -> ExtractionResult:
        """
        Fallback pattern-based interpretation.

        @param query: Query to interpret
        @return: Interpretation result with lower confidence
        """
        patterns = {
            "price": [
                r'under\s+[€$]?(\d+)',
                r'below\s+[€$]?(\d+)',
                r'max\s+[€$]?(\d+)',
                r'[€$](\d+)\s+or\s+less'
            ],
            "date": [
                r'(today|tonight)',
                r'(tomorrow)',
                r'(weekend|this weekend)',
                r'(next week)',
                r'(this month)'
            ],
            "genre": [
                r'(jazz|rock|pop|classical|electronic|hip.?hop|folk|blues)',
                r'(comedy|theater|dance|opera|musical)'
            ],
            "location": [
                r'(?:in|at|near)\s+([A-Z][A-Za-z\s]+)',
                r'([A-Z][A-Za-z\s]+)\s+area'
            ]
        }

        extracted = {}
        for field, field_patterns in patterns.items():
            for pattern in field_patterns:
                match = re.search(pattern, query, re.IGNORECASE)
                if match:
                    extracted[field] = match.group(1) if match.groups() else match.group()
                    break

        # Create query interpretation
        query_data = SearchQuerySchema(
            intent="find_events",
            genre=extracted.get("genre"),
            location=extracted.get("location"),
            price_max=self._parse_price(extracted.get("price")),
            semantic_query=query,
            keywords=self._extract_keywords(query)
        )

        return self._map_to_result(
            query_data,
            confidence=0.6,  # Lower confidence for pattern interpretation
            model_used="pattern_fallback",
            cost=0.0
        )

    def _map_to_result(
        self,
        query_data: SearchQuerySchema,
        confidence: float,
        model_used: str,
        cost: float
    ) -> ExtractionResult:
        """
        Map SearchQuerySchema to ExtractionResult.

        @param query_data: Interpreted query data
        @param confidence: Interpretation confidence
        @param model_used: Model identifier
        @param cost: Interpretation cost
        @return: ExtractionResult for search
        """
        # Build search filters
        search_filters = {}
        if query_data.genre:
            search_filters["genre"] = query_data.genre
        if query_data.location:
            search_filters["location"] = query_data.location
        if query_data.price_max:
            search_filters["price_max"] = query_data.price_max
        if query_data.price_min:
            search_filters["price_min"] = query_data.price_min
        if query_data.event_type:
            search_filters["event_type"] = query_data.event_type

        # Create result for search usage
        result = ExtractionResult(
            # Basic fields
            event_name=None,  # Not extracting specific events
            venue_name=query_data.location,
            description=f"Search for {query_data.intent}",

            # Search-specific data
            semantic_query=query_data.semantic_query,
            search_filters=search_filters,

            # Query interpretation data
            event_data={
                "intent": query_data.intent,
                "event_type": query_data.event_type,
                "genre": query_data.genre,
                "location": query_data.location,
                "price_max": query_data.price_max,
                "price_min": query_data.price_min,
                "keywords": query_data.keywords,
                "semantic_query": query_data.semantic_query
            },

            # Metadata
            status=(
                ExtractionStatus.SUCCESS if confidence > 0.7
                else ExtractionStatus.PARTIAL_SUCCESS
            ),
            confidence=confidence,
            model_used=model_used,
            estimated_cost_usd=cost
        )

        return result

    def _extract_keywords(self, query: str) -> list[str]:
        """Extract keywords from query."""
        # Remove common words
        stop_words = {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
            "of", "with", "by", "is", "are", "was", "were", "be", "been", "being",
            "have", "has", "had", "do", "does", "did", "will", "would", "could",
            "should", "may", "might", "can", "i", "you", "he", "she", "it", "we",
            "they", "this", "that", "these", "those", "looking", "find", "search"
        }

        words = re.findall(r'\b\w+\b', query.lower())
        return [word for word in words if word not in stop_words and len(word) > 2]

    def _parse_price(self, price_str: Optional[str]) -> Optional[float]:
        """Parse price from string."""
        if not price_str:
            return None

        # Extract number from price string
        match = re.search(r'(\d+(?:\.\d{2})?)', price_str)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass

        return None

    def _estimate_cost(self, response: dict[str, Any]) -> float:
        """Estimate cost from response."""
        usage = response.get("usage", {})
        total_tokens = usage.get("total_tokens", 0)
        # Rough estimate - actual cost tracking is in provider
        return (total_tokens / 1000) * 0.0001  # Query model is cheaper

    async def health_check(self) -> dict[str, str]:
        """Check interpreter health."""
        provider_stats = self.provider.get_stats()
        return {
            "query_interpreter": "healthy",
            "provider": (
                "healthy" if provider_stats["circuit_breaker_state"] == "closed"
                else "degraded"
            ),
            "total_cost_usd": str(provider_stats["total_cost_usd"])
        }
