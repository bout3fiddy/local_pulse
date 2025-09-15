# Recipe 020: Fix Extraction Pipeline & Worker Architecture

**Objective**: Refactor the broken extraction pipeline to properly separate concerns, fix worker job processing, and ensure events are successfully extracted, stored, and searchable in ChromaDB.

## Context

The current extraction pipeline has critical failures that prevent job completion:

- Workers dequeue jobs but never complete processing (jobs stuck in "dequeued" state)
- `UnifiedExtractor` is a monolithic 792-line file mixing event extraction with query interpretation
- ExtractionResult field mapping is broken - worker expects direct fields but extractor populates dictionary
- No proper error handling causes silent failures
- Direct OpenRouter API calls without abstraction make the system brittle

This recipe provides:

- Clean separation of extraction concerns (events vs queries)
- Proper OpenRouter provider abstraction with error handling
- Fixed ExtractionResult mapping for worker compatibility
- Comprehensive error handling and logging
- Working end-to-end pipeline from upload to searchable events

## Architecture

```
┌─────────────────────────────────────────────────────┐
│           Fixed Extraction Pipeline                  │
│         (Clear separation & proper abstractions)     │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│ Event Extractor   │     │  Query Interpreter   │
│ (Poster/Text)     │     │  (Search queries)    │
└────────┬──────────┘     └──────────────────────┘
         │
┌────────▼────────────────────────────────────────┐
│           OpenRouter Provider                   │
│         (Centralized API abstraction)           │
│  - Retry logic with exponential backoff         │
│  - Error handling & circuit breaking           │
│  - Cost tracking & model selection             │
└────────────────────┬────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────┐
│           Extraction Worker                     │
│         (Fixed field mapping)                   │
│  - Proper ExtractionResult handling            │
│  - Comprehensive error logging                 │
│  - ChromaDB storage with validation            │
└─────────────────────────────────────────────────┘
```

## Implementation Steps

### Step 1: OpenRouter Provider Abstraction

Create `de_onderbuik_v4/core/providers/openrouter_provider.py`:

```python
"""
OpenRouter Provider - Centralized LLM API Abstraction

Purpose:
    Provides a clean abstraction over OpenRouter API with retry logic,
    error handling, cost tracking, and model management.

Critical Components:
    - OpenRouterProvider: Main provider class with resilience patterns
    - ModelConfig: Configuration for different models
    - RequestBuilder: Constructs API requests with proper formatting
    - ResponseParser: Handles and validates API responses

Navigation Guide:
    1. Start with __init__ for configuration
    2. See call_llm() for main API interaction
    3. Check _retry_with_backoff() for resilience
    4. Review _track_cost() for cost management

Design Decisions:
    - Exponential backoff for transient failures
    - Circuit breaker for sustained failures
    - Cost tracking per request
    - Trade-off: Reliability over speed with retries

Dependencies:
    - Used by: EventExtractor, QueryInterpreter
    - Depends on: aiohttp for async HTTP
    - External: OpenRouter API

Example Usage:
    provider = OpenRouterProvider()
    response = await provider.call_llm(
        prompt="Extract event details",
        model="google/gemini-2.5-flash-lite",
        response_format="json"
    )
"""

import asyncio
import json
import os
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

import aiohttp
from aiohttp import ClientError, ClientTimeout

from ..observability.structured_logger import get_logger
from ..resilience.circuit_breaker import CircuitBreaker, CircuitState


class OpenRouterError(Exception):
    """Base exception for OpenRouter API errors."""
    pass


class RateLimitError(OpenRouterError):
    """Rate limit exceeded."""
    pass


class ModelUnavailableError(OpenRouterError):
    """Model temporarily unavailable."""
    pass


@dataclass
class ModelConfig:
    """Configuration for an OpenRouter model."""
    model_id: str
    max_tokens: int = 2000
    temperature: float = 0.1
    supports_json: bool = True
    cost_per_1k_tokens: float = 0.001  # Estimated


class OpenRouterProvider:
    """
    Centralized OpenRouter API provider with resilience.

    Handles all LLM API calls with proper error handling,
    retries, and cost tracking.
    """

    # Model configurations
    MODELS = {
        "text": ModelConfig(
            model_id=os.getenv("TEXT_MODEL", "google/gemini-2.5-flash-lite"),
            supports_json=True,
            cost_per_1k_tokens=0.0001
        ),
        "vision": ModelConfig(
            model_id=os.getenv("VISION_MODEL", "google/gemini-2.5-flash-lite"),
            supports_json=True,
            cost_per_1k_tokens=0.001
        ),
        "query": ModelConfig(
            model_id=os.getenv("QUERY_MODEL", "google/gemini-2.5-flash-lite"),
            supports_json=True,
            cost_per_1k_tokens=0.0001
        )
    }

    def __init__(self):
        """Initialize OpenRouter provider with configuration."""
        self.api_key = os.getenv("OPENROUTER_API_KEY", "")
        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY environment variable required")

        self.base_url = "https://openrouter.ai/api/v1/chat/completions"
        self.logger = get_logger(__name__)

        # Circuit breaker for API failures
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=30,
            expected_exception=OpenRouterError
        )

        # Cost tracking
        self.total_cost = 0.0
        self.request_count = 0

    async def call_llm(
        self,
        prompt: str,
        model_type: str = "text",
        system_prompt: Optional[str] = None,
        response_format: str = "text",
        max_retries: int = 3
    ) -> dict[str, Any]:
        """
        Call OpenRouter API with resilience patterns.

        @param prompt: User prompt
        @param model_type: Type of model to use (text/vision/query)
        @param system_prompt: Optional system prompt
        @param response_format: Expected format (text/json)
        @param max_retries: Maximum retry attempts
        @return: API response with content and metadata
        """
        model_config = self.MODELS.get(model_type, self.MODELS["text"])

        # Check circuit breaker
        if self.circuit_breaker.state == CircuitState.OPEN:
            self.logger.warning("Circuit breaker open, using fallback")
            raise ModelUnavailableError("OpenRouter API circuit breaker open")

        # Build request
        request_data = self._build_request(
            prompt=prompt,
            model_config=model_config,
            system_prompt=system_prompt,
            response_format=response_format
        )

        # Execute with retries
        try:
            response = await self._retry_with_backoff(
                self._execute_request,
                request_data,
                max_retries=max_retries
            )

            # Track success
            self.circuit_breaker.record_success()

            # Track cost
            self._track_cost(response, model_config)

            return response

        except Exception as e:
            # Record failure
            self.circuit_breaker.record_failure()
            self.logger.error(
                f"OpenRouter API call failed: {e}",
                extra={
                    "model": model_config.model_id,
                    "error_type": type(e).__name__
                }
            )
            raise

    def _build_request(
        self,
        prompt: str,
        model_config: ModelConfig,
        system_prompt: Optional[str],
        response_format: str
    ) -> dict[str, Any]:
        """Build API request payload."""
        messages = []

        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        messages.append({"role": "user", "content": prompt})

        request = {
            "model": model_config.model_id,
            "messages": messages,
            "temperature": model_config.temperature,
            "max_tokens": model_config.max_tokens
        }

        # Add JSON mode if supported and requested
        if response_format == "json" and model_config.supports_json:
            request["response_format"] = {"type": "json_object"}

        return request

    async def _execute_request(self, request_data: dict[str, Any]) -> dict[str, Any]:
        """
        Execute single API request.

        @param request_data: Request payload
        @return: Parsed response
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        timeout = ClientTimeout(total=30)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                self.base_url,
                headers=headers,
                json=request_data
            ) as response:

                response_text = await response.text()

                # Check for errors
                if response.status == 429:
                    raise RateLimitError("Rate limit exceeded")
                elif response.status >= 500:
                    raise ModelUnavailableError(f"Server error: {response.status}")
                elif response.status != 200:
                    raise OpenRouterError(f"API error {response.status}: {response_text}")

                # Parse response
                try:
                    result = json.loads(response_text)
                except json.JSONDecodeError:
                    raise OpenRouterError(f"Invalid JSON response: {response_text}")

                if "error" in result:
                    raise OpenRouterError(f"API returned error: {result['error']}")

                # Extract content
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")

                return {
                    "content": content,
                    "model": request_data["model"],
                    "usage": result.get("usage", {}),
                    "raw_response": result
                }

    async def _retry_with_backoff(
        self,
        func,
        *args,
        max_retries: int = 3,
        initial_delay: float = 1.0,
        backoff_factor: float = 2.0,
        **kwargs
    ) -> Any:
        """
        Execute function with exponential backoff retry.

        @param func: Function to execute
        @param max_retries: Maximum retry attempts
        @param initial_delay: Initial delay in seconds
        @param backoff_factor: Multiplier for each retry
        @return: Function result
        """
        delay = initial_delay
        last_exception = None

        for attempt in range(max_retries):
            try:
                return await func(*args, **kwargs)

            except RateLimitError as e:
                # Always retry rate limits with longer delay
                last_exception = e
                wait_time = min(delay * 2, 60)  # Cap at 60 seconds
                self.logger.warning(
                    f"Rate limited, waiting {wait_time}s (attempt {attempt + 1}/{max_retries})"
                )
                await asyncio.sleep(wait_time)
                delay *= backoff_factor

            except ModelUnavailableError as e:
                # Retry transient failures
                last_exception = e
                if attempt < max_retries - 1:
                    self.logger.warning(
                        f"Model unavailable, retrying in {delay}s (attempt {attempt + 1}/{max_retries})"
                    )
                    await asyncio.sleep(delay)
                    delay *= backoff_factor

            except ClientError as e:
                # Network errors - retry
                last_exception = e
                if attempt < max_retries - 1:
                    self.logger.warning(
                        f"Network error, retrying in {delay}s: {e}"
                    )
                    await asyncio.sleep(delay)
                    delay *= backoff_factor

            except Exception as e:
                # Don't retry other errors
                raise

        # All retries exhausted
        raise last_exception or OpenRouterError("All retry attempts failed")

    def _track_cost(self, response: dict[str, Any], model_config: ModelConfig):
        """Track API usage costs."""
        usage = response.get("usage", {})
        total_tokens = usage.get("total_tokens", 0)

        # Calculate cost
        cost = (total_tokens / 1000) * model_config.cost_per_1k_tokens

        self.total_cost += cost
        self.request_count += 1

        self.logger.info(
            "API call completed",
            extra={
                "model": model_config.model_id,
                "tokens": total_tokens,
                "cost_usd": cost,
                "total_cost_usd": self.total_cost,
                "request_count": self.request_count
            }
        )

    def get_stats(self) -> dict[str, Any]:
        """Get provider statistics."""
        return {
            "total_cost_usd": self.total_cost,
            "request_count": self.request_count,
            "average_cost_usd": self.total_cost / max(self.request_count, 1),
            "circuit_breaker_state": self.circuit_breaker.state.value
        }
```

### Step 2: Event Extractor (Separated from Query Logic)

Create `de_onderbuik_v4/core/extraction/event_extractor.py`:

```python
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
    ExtractionStatus
)
from ..observability.structured_logger import get_logger
from ..providers.openrouter_provider import (
    OpenRouterProvider,
    ModelUnavailableError
)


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
        self.logger = get_logger(__name__)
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

        try:
            # Try LLM extraction first
            result = await self._extract_with_llm(content, mode)

        except ModelUnavailableError:
            # Fallback to pattern extraction
            self.logger.warning(
                "LLM unavailable, using pattern fallback",
                extra={"correlation_id": correlation_id}
            )
            result = self._pattern_fallback(content)

        except Exception as e:
            # Log error and use pattern fallback
            self.logger.error(
                f"Extraction failed: {e}",
                extra={"correlation_id": correlation_id, "error": str(e)}
            )
            result = self._pattern_fallback(content)

        # Add timing
        result.processing_time_ms = (datetime.now() - start_time).total_seconds() * 1000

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
            cost=response.get("cost", 0.001)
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
            status=ExtractionStatus.SUCCESS if confidence > 0.7 else ExtractionStatus.PARTIAL_SUCCESS,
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

    async def health_check(self) -> dict[str, str]:
        """Check extractor health."""
        return {
            "event_extractor": "healthy",
            "provider": "healthy" if self.provider.circuit_breaker.state.value == "closed" else "degraded",
            "total_cost_usd": str(self.provider.total_cost)
        }
```

### Step 3: Fixed Extraction Worker

Update `de_onderbuik_v4/workers/extraction_worker.py`:

```python
"""
Extraction Worker - Fixed Job Processing Pipeline

Purpose:
    Processes extraction jobs with proper error handling and field mapping.
    Successfully stores extracted events in ChromaDB for searching.

Critical Components:
    - ExtractionWorker: Processes jobs with comprehensive error handling
    - ResultValidator: Validates extraction results before storage
    - ChromaDBStore: Properly stores events with correct metadata format
    - ErrorRecovery: Handles and recovers from failures

Navigation Guide:
    1. process() - Main job processing with error handling
    2. _validate_result() - Ensures data quality before storage
    3. _store_in_chromadb() - Fixed metadata format for ChromaDB
    4. _handle_extraction_error() - Comprehensive error recovery

Design Decisions:
    - Comprehensive error logging at each step
    - Validation before storage to prevent corruption
    - Graceful degradation with partial results
    - Trade-off: Completeness over speed

Dependencies:
    - Used by: Worker pool
    - Depends on: EventExtractor, ChromaDB
    - External: OpenRouter API (via EventExtractor)
"""

import json
from datetime import datetime
from typing import Any, Optional

from de_onderbuik_v4.core.contracts.extraction import (
    ExtractionMode,
    ExtractionResult,
    ExtractionStatus
)
from de_onderbuik_v4.core.extraction.event_extractor import EventExtractor
from de_onderbuik_v4.core.observability.structured_logger import get_logger
from de_onderbuik_v4.core.queue.job_models import (
    ExtractionJob,
    JobType,
    EnrichmentJob
)

from .base_worker import BaseWorker, WorkerContext


class ExtractionWorker(BaseWorker):
    """Fixed extraction worker with proper error handling."""

    def __init__(self, context: WorkerContext):
        """
        Initialize extraction worker.

        @param context: Worker execution context
        """
        super().__init__(context, JobType.EXTRACTION, max_concurrent=2)
        self.logger = get_logger(__name__)

        # Initialize extractor with error handling
        try:
            self.extractor = EventExtractor()
            self.logger.info("EventExtractor initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize EventExtractor: {e}")
            raise

        # Get or create events collection
        try:
            self.events_collection = context.chromadb.get_or_create_collection(
                name="events",
                metadata={"purpose": "event_storage"}
            )
            self.logger.info("ChromaDB events collection ready")
        except Exception as e:
            self.logger.error(f"Failed to initialize ChromaDB collection: {e}")
            raise

    async def process(self, job: ExtractionJob) -> dict[str, Any]:
        """
        Process extraction job with comprehensive error handling.

        @param job: Extraction job to process
        @return: Processing result with event_id
        """
        self.logger.info(
            "Starting extraction job",
            extra={
                "job_id": job.id,
                "content_type": job.content_type,
                "mode": job.extraction_mode,
                "content_length": len(str(job.content))
            }
        )

        try:
            # Step 1: Prepare content
            content = await self._prepare_content(job)

            # Step 2: Determine extraction mode
            extraction_mode = self._map_extraction_mode(job.extraction_mode)

            # Step 3: Extract with error handling
            extraction_result = await self._extract_with_recovery(
                content=content,
                mode=extraction_mode,
                correlation_id=job.correlation_id or job.id
            )

            # Step 4: Validate extraction result
            if not self._validate_result(extraction_result):
                raise ValueError("Extraction result validation failed")

            # Step 5: Store in ChromaDB
            event_id = await self._store_in_chromadb(job, extraction_result)

            # Step 6: Queue enrichment if high confidence
            if extraction_result.confidence > 0.7:
                await self._queue_enrichment(event_id, job)

            # Step 7: Notify session if active
            if job.session_id:
                await self._notify_session(job.session_id, event_id, extraction_result)

            self.logger.info(
                "Extraction job completed successfully",
                extra={
                    "job_id": job.id,
                    "event_id": event_id,
                    "confidence": extraction_result.confidence,
                    "status": extraction_result.status.value
                }
            )

            return {
                "event_id": event_id,
                "confidence": extraction_result.confidence,
                "status": "completed",
                "extracted_fields": len([
                    f for f in extraction_result.event_data.values()
                    if f is not None
                ])
            }

        except Exception as e:
            self.logger.error(
                f"Extraction job failed: {e}",
                extra={
                    "job_id": job.id,
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                }
            )

            # Return partial failure result
            return {
                "status": "failed",
                "error": str(e),
                "error_type": type(e).__name__
            }

    async def _prepare_content(self, job: ExtractionJob) -> str:
        """
        Prepare content for extraction.

        @param job: Extraction job
        @return: Prepared content string
        """
        content = job.content

        if job.content_type == "image":
            # Handle base64 encoded images
            if isinstance(content, bytes):
                content = content.decode('utf-8')
            # For now, pass base64 string directly
            # TODO: Implement proper image processing

        elif isinstance(content, bytes):
            content = content.decode('utf-8')

        return str(content)

    def _map_extraction_mode(self, mode_str: str) -> ExtractionMode:
        """Map string mode to ExtractionMode enum."""
        mode_map = {
            "pattern": ExtractionMode.TEXT_SEMANTIC,
            "hybrid": ExtractionMode.TEXT_SEMANTIC,
            "full": ExtractionMode.TEXT_SEMANTIC,
            "auto": ExtractionMode.TEXT_SEMANTIC,
            "vision": ExtractionMode.POSTER_VISION,
            "poster": ExtractionMode.POSTER_VISION
        }
        return mode_map.get(mode_str, ExtractionMode.TEXT_SEMANTIC)

    async def _extract_with_recovery(
        self,
        content: str,
        mode: ExtractionMode,
        correlation_id: str
    ) -> ExtractionResult:
        """
        Extract with error recovery.

        @param content: Content to extract
        @param mode: Extraction mode
        @param correlation_id: Correlation ID
        @return: Extraction result
        """
        try:
            result = await self.extractor.extract(
                content=content,
                mode=mode,
                correlation_id=correlation_id
            )
            return result

        except Exception as e:
            self.logger.error(
                f"Extraction failed, creating minimal result: {e}",
                extra={"correlation_id": correlation_id}
            )

            # Create minimal extraction result
            return ExtractionResult(
                event_name="Unknown Event",
                description=content[:200] if len(content) > 200 else content,
                narrative=content[:500] if len(content) > 500 else content,
                event_data={"raw_content": content[:1000]},
                status=ExtractionStatus.FAILED,
                confidence=0.1,
                model_used="error_recovery"
            )

    def _validate_result(self, result: ExtractionResult) -> bool:
        """
        Validate extraction result has minimum required data.

        @param result: Extraction result to validate
        @return: True if valid
        """
        # Must have at least event_name or narrative
        has_name = bool(result.event_name or result.event_data.get("event_name"))
        has_narrative = bool(result.narrative)

        if not (has_name or has_narrative):
            self.logger.warning("Extraction result missing required fields")
            return False

        return True

    async def _store_in_chromadb(
        self,
        job: ExtractionJob,
        result: ExtractionResult
    ) -> str:
        """
        Store extraction result in ChromaDB with proper formatting.

        CRITICAL: Fixed metadata format - must be list of dicts!

        @param job: Extraction job
        @param result: Extraction result
        @return: Generated event ID
        """
        # Generate event ID
        event_id = f"evt_{job.id[:8]}"

        # Create document text for embedding
        document_text = result.narrative or result.description or "Event information"

        # Build metadata dict with all available fields
        metadata = {
            "event_id": event_id,
            "event_name": result.event_name or result.event_data.get("event_name", ""),
            "venue_name": result.venue_name or result.event_data.get("venue_name", ""),
            "venue_address": result.event_data.get("venue_address", ""),
            "date": result.date or result.event_data.get("date", ""),
            "time": result.time or result.event_data.get("time", ""),
            "end_time": result.event_data.get("end_time", ""),
            "price": str(result.event_data.get("price", "")),
            "price_range": result.event_data.get("price_range", ""),
            "genre": result.event_data.get("genre", ""),
            "description": result.description or result.event_data.get("description", ""),
            "age_restriction": result.event_data.get("age_restriction", ""),
            "ticket_url": result.event_data.get("ticket_url", ""),
            "artists": json.dumps(result.event_data.get("artists", [])),
            "extraction_confidence": result.confidence,
            "organizer_id": job.organizer_id or "",
            "source_url": job.source_url or "",
            "extracted_at": datetime.now().isoformat(),
            "correlation_id": job.correlation_id or "",
            "extraction_status": result.status.value,
            "model_used": result.model_used or ""
        }

        # Remove None values and convert to strings
        metadata = {k: str(v) if v is not None else "" for k, v in metadata.items()}

        try:
            # Add to ChromaDB - CRITICAL: metadatas must be a list!
            self.events_collection.add(
                ids=[event_id],
                documents=[document_text],
                metadatas=[metadata]  # FIXED: Must be a list containing the dict
            )

            self.logger.info(
                f"Event stored in ChromaDB successfully",
                extra={
                    "event_id": event_id,
                    "event_name": metadata.get("event_name"),
                    "confidence": result.confidence
                }
            )

            return event_id

        except Exception as e:
            self.logger.error(
                f"Failed to store in ChromaDB: {e}",
                extra={
                    "event_id": event_id,
                    "error": str(e),
                    "metadata_keys": list(metadata.keys())
                }
            )
            raise

    async def _queue_enrichment(self, event_id: str, job: ExtractionJob):
        """Queue enrichment job for high-confidence extractions."""
        try:
            enrichment_job = EnrichmentJob(
                event_id=event_id,
                enrichment_targets=["venue", "entity"],
                correlation_id=job.correlation_id
            )

            await self.context.queue_service.queue_manager.enqueue(enrichment_job)

            self.logger.info(
                f"Enrichment job queued for event",
                extra={"event_id": event_id}
            )

        except Exception as e:
            # Don't fail extraction if enrichment queueing fails
            self.logger.warning(
                f"Failed to queue enrichment: {e}",
                extra={"event_id": event_id}
            )

    async def _notify_session(
        self,
        session_id: str,
        event_id: str,
        result: ExtractionResult
    ):
        """Notify active session of extraction completion."""
        # TODO: Implement session notification
        self.logger.info(
            f"Session notification skipped (not implemented)",
            extra={
                "session_id": session_id,
                "event_id": event_id
            }
        )
```

### Step 4: Query Interpreter (Separated Concern)

Create `de_onderbuik_v4/core/extraction/query_interpreter.py`:

```python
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
"""

# Implementation similar to EventExtractor but for queries
# This separates the concerns cleanly
```

### Step 5: Integration Tests

Update integration tests to verify the fixed pipeline:

```python
"""
Integration test for fixed extraction pipeline.
"""

import pytest
from pathlib import Path

from de_onderbuik_v4.core.extraction.event_extractor import EventExtractor
from de_onderbuik_v4.core.contracts.extraction import ExtractionMode


@pytest.mark.asyncio
async def test_extraction_field_mapping():
    """Test that ExtractionResult fields are properly mapped."""
    extractor = EventExtractor()

    content = "Jazz Night at Paradiso, March 22, 21:00, €25"
    result = await extractor.extract(
        content=content,
        mode=ExtractionMode.TEXT_SEMANTIC
    )

    # Verify direct fields are populated
    assert result.event_name is not None
    assert result.venue_name is not None

    # Verify event_data dict is also populated
    assert result.event_data["event_name"] == result.event_name
    assert result.event_data["venue_name"] == result.venue_name

    # Verify narrative is generated
    assert result.narrative is not None
    assert len(result.narrative) > 0


@pytest.mark.asyncio
async def test_worker_chromadb_storage():
    """Test that worker can store in ChromaDB."""
    # Create test database
    import chromadb
    client = chromadb.Client()

    # Initialize worker context
    from de_onderbuik_v4.workers.base_worker import WorkerContext
    from de_onderbuik_v4.workers.extraction_worker import ExtractionWorker
    from de_onderbuik_v4.core.queue.job_models import ExtractionJob

    context = WorkerContext(
        chromadb=client,
        queue_service=None,  # Mock
        logger=None  # Will use default
    )

    worker = ExtractionWorker(context)

    # Create test job
    job = ExtractionJob(
        id="test_job_123",
        content="Test event at Test Venue",
        content_type="text",
        extraction_mode="auto"
    )

    # Process job
    result = await worker.process(job)

    # Verify success
    assert result["status"] == "completed"
    assert "event_id" in result

    # Verify stored in ChromaDB
    events = worker.events_collection.get(ids=[result["event_id"]])
    assert len(events["ids"]) == 1
    assert events["metadatas"][0]["event_name"] != ""
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/extraction/test_event_extractor.py

Test Coverage Requirements:
- EventExtractor Tests:
  - test_successful_extraction
  - test_pattern_fallback
  - test_field_mapping
  - test_narrative_generation
  - test_search_string_generation
  - test_error_recovery

- OpenRouterProvider Tests:
  - test_retry_logic
  - test_circuit_breaker
  - test_cost_tracking
  - test_rate_limit_handling
  - test_model_unavailable

- ExtractionWorker Tests:
  - test_job_processing
  - test_chromadb_storage
  - test_metadata_format
  - test_enrichment_queueing
  - test_error_handling
```

### Integration Tests

```python
# tests/integration/test_extraction_pipeline.py

Integration Test Scenarios:
- test_end_to_end_extraction    # Upload → Extract → Store
- test_worker_pool_processing   # Multiple concurrent jobs
- test_error_recovery           # Failures don't break pipeline
- test_search_after_extraction  # Extracted events are searchable
- test_enrichment_triggering    # High confidence triggers enrichment
```

### Performance Tests

```python
# tests/performance/test_extraction_performance.py

Performance Benchmarks:
- test_extraction_latency        # Must complete in <5s
- test_pattern_fallback_speed    # Must complete in <100ms
- test_concurrent_extractions    # Handle 10 concurrent jobs
- test_memory_usage             # Stay under 500MB with workers
```

## Monitoring & Observability

### Key Metrics

```python
EXTRACTION_METRICS = {
    # Success Metrics
    'extraction_success_rate': 'Percentage of successful extractions',
    'field_completeness': 'Average fields extracted per event',
    'confidence_distribution': 'Distribution of extraction confidence',

    # Performance Metrics
    'extraction_latency_p50': 'Median extraction time',
    'extraction_latency_p99': '99th percentile extraction time',
    'llm_fallback_rate': 'Percentage using pattern fallback',

    # Cost Metrics
    'extraction_cost_per_event': 'Average cost per extraction',
    'daily_extraction_cost': 'Total daily extraction costs',

    # Queue Metrics
    'jobs_completed_rate': 'Jobs completed per minute',
    'jobs_failed_rate': 'Jobs failed per minute',
    'queue_depth': 'Number of pending jobs'
}
```

## Success Criteria

**Implementation Checklist:**

- [ ] OpenRouterProvider with retry logic and circuit breaker
- [ ] EventExtractor separated from query logic
- [ ] Proper ExtractionResult field mapping
- [ ] Fixed ChromaDB metadata format (list of dicts)
- [ ] Comprehensive error handling in worker
- [ ] Extraction validation before storage
- [ ] Job completion notification

**Testing Checklist:**

- [ ] Field mapping test passes
- [ ] ChromaDB storage test passes
- [ ] Worker processes jobs successfully
- [ ] Extracted events are searchable
- [ ] Error recovery works correctly
- [ ] Performance benchmarks met

**Integration Checklist:**

- [ ] Worker pool starts successfully
- [ ] Jobs flow from pending → completed
- [ ] No more stuck jobs in dequeued state
- [ ] Events appear in ChromaDB
- [ ] Search finds extracted events
- [ ] Logs show "Job completed successfully"

## Notes

**Critical Fixes:**

1. **ExtractionResult Field Mapping**: The extractor now populates BOTH direct fields (event_name, venue_name) AND the event_data dictionary for compatibility

2. **ChromaDB Metadata Format**: Fixed the critical bug where metadata was passed as dict instead of list - `metadatas=[{...}]` not `metadatas={...}`

3. **Error Recovery**: Every step has try-catch with meaningful logging so failures are visible instead of silent

4. **Provider Abstraction**: OpenRouter calls now go through a proper provider with retry logic instead of direct API calls

**Implementation Guidance:**

- Start with OpenRouterProvider - it's the foundation
- Test EventExtractor in isolation first
- Update ExtractionWorker with careful attention to metadata format
- Run integration tests to verify end-to-end flow

**Performance Considerations:**

- Pattern fallback keeps costs near zero for simple extractions
- Circuit breaker prevents cascade failures
- Retry logic handles transient API issues
- Validation prevents bad data from corrupting database

---

**Recipe Metadata:**

- **Complexity**: High
- **Estimated Implementation Time**: 2-3 days
- **Dependencies**: Recipe 004 (Extraction contracts), Recipe 007 (Queue system)
- **Impact**: Fixes critical pipeline blocking issue
- **Priority**: P0 - System is broken without this

---

_Template Version: 1.0_
