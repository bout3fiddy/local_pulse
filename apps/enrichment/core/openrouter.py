"""
OpenRouter API Utility - Simple LLM Text Generation

Purpose:
    Standalone utility for making OpenRouter API calls to generate text responses
    from various language models. Provides a clean interface for text generation
    with comprehensive error handling and environment-based configuration.

Design Principles:
    - SRP: Separated response parsing, cost tracking, and HTTP communication
    - DIP: Cost tracker is injected, not globally accessed
    - Testability: Each component can be tested independently

Critical Components:
    - OpenRouterClient: Main class handling API communication
    - ResponseParser: Handles API response parsing (SRP)
    - CostTrackingMixin: Handles cost calculation and tracking (SRP)
    - Environment-based configuration using python-dotenv

Example Usage:
    from apps.enrichment.core.openrouter import OpenRouterClient

    client = OpenRouterClient()
    response = client.generate_text("Explain quantum computing in simple terms")
    print(response)
"""

import asyncio
import json
import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.enrichment.config import OPENROUTER_API_URL
from apps.shared.constants import HTTP_OK
from apps.shared.settings import settings

# Load environment variables

logger = logging.getLogger(__name__)

# Constants
DEFAULT_TIMEOUT_SECONDS = 30.0
JITTER_MAX_FRACTION = 0.25
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
_SYSTEM_RANDOM = random.SystemRandom()


# =============================================================================
# Exceptions
# =============================================================================


class OpenRouterError(Exception):
    """Base exception for OpenRouter API related errors."""

    pass


class OpenRouterConfigurationError(OpenRouterError):
    """Raised when OpenRouter API configuration is invalid."""

    pass


class OpenRouterAPIError(OpenRouterError):
    """Raised when OpenRouter API request fails."""

    pass


# =============================================================================
# Response Parser - Single Responsibility: Parse API responses
# =============================================================================


@dataclass
class ParsedResponse:
    """Parsed response from OpenRouter API."""

    content: str
    input_tokens: int
    output_tokens: int
    actual_cost: float
    generation_id: str


class OpenRouterMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    content: str | None = None


class OpenRouterChoice(BaseModel):
    model_config = ConfigDict(extra="ignore")
    message: OpenRouterMessage


class OpenRouterUsage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_cost: float = 0.0


class OpenRouterResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str | None = None
    choices: list[OpenRouterChoice]
    usage: OpenRouterUsage = Field(default_factory=OpenRouterUsage)


class ResponseParser:
    """
    Parses OpenRouter API responses.

    Single Responsibility: Only handles response parsing, not HTTP or cost tracking.
    """

    def parse(self, response_data: dict[str, Any]) -> ParsedResponse:
        """
        Parse OpenRouter API response and extract content and usage.

        @param response_data: Raw API response data
        @return: ParsedResponse with content and usage data
        @raises OpenRouterAPIError: If response format is invalid
        """
        try:
            parsed = OpenRouterResponsePayload.model_validate(response_data)
        except ValidationError as exc:
            error_msg = "Invalid response format from OpenRouter API"
            logger.error("%s: %s", error_msg, exc)
            raise OpenRouterAPIError(error_msg) from exc

        if not parsed.choices:
            raise OpenRouterAPIError("No choices found in API response")

        content = parsed.choices[0].message.content or ""
        if not content:
            logger.warning("Empty content received from OpenRouter API")

        usage = parsed.usage

        return ParsedResponse(
            content=content.strip(),
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            actual_cost=usage.total_cost,
            generation_id=parsed.id or "unknown",
        )


# =============================================================================
# Cost Tracker Protocol - Dependency Inversion
# =============================================================================


class CostTrackerProtocol(Protocol):
    """Protocol for cost tracking (DIP: depend on abstraction)."""

    def calculate_openrouter_cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        images: int = 0,
    ) -> float:
        """Calculate cost for OpenRouter API call."""
        ...

    def track_api_call(
        self,
        provider: Any,
        cost: float,
        metadata: dict[str, Any] | None = None,
        duration_ms: float = 0.0,
        *,
        success: bool = True,
        error_message: str | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> None:
        """Track an API call with its cost."""
        ...


# =============================================================================
# Request Builder - Single Responsibility: Build API requests
# =============================================================================


class RequestBuilder:
    """Builds HTTP requests for OpenRouter API."""

    def __init__(self, api_key: str) -> None:
        """
        Initialize with API key.

        @param api_key: OpenRouter API key
        """
        self.api_key = api_key

    def build_headers(self) -> dict[str, str]:
        """Build request headers for OpenRouter API."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/local-pulse/local-pulse",
            "X-Title": "Local Pulse Event Analysis",
        }

    def build_payload(
        self,
        query: str,
        model: str,
        max_tokens: int | None,
        temperature: float,
    ) -> dict[str, Any]:
        """
        Build request payload for OpenRouter API.

        @param query: Input text query
        @param model: Model name
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature
        @return: Request payload dictionary
        """
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": query}],
            "temperature": temperature,
            "stream": False,
            "usage": {"include": True},
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        return payload

    def build_multimodal_payload(
        self,
        prompt: str,
        base64_image: str,
        model: str,
        max_tokens: int | None,
        temperature: float,
    ) -> dict[str, Any]:
        """
        Build multimodal request payload with image and text.

        @param prompt: Text prompt
        @param base64_image: Base64 encoded image data
        @param model: Model name
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature
        @return: Request payload dictionary
        """
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"},
                        },
                    ],
                }
            ],
            "temperature": temperature,
            "stream": False,
            "usage": {"include": True},
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        return payload


# =============================================================================
# OpenRouter Client - Orchestrates API calls
# =============================================================================


class OpenRouterClient:
    """
    OpenRouter API client for text generation.

    Provides a simple interface to query OpenRouter's LLM models and retrieve
    generated text responses with proper error handling.

    Design:
    - SRP: HTTP communication only, delegates parsing and cost tracking
    - DIP: Cost tracker is injected, not globally accessed
    """

    # Type annotations - guaranteed non-None after __init__ (raises if missing)
    api_key: str
    model: str
    timeout: float

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int | None = None,
        retry_backoff_base_seconds: float | None = None,
        retry_backoff_max_seconds: float | None = None,
        cost_tracker: CostTrackerProtocol | None = None,
        response_parser: ResponseParser | None = None,
    ) -> None:
        """
        Initialize OpenRouter client with API configuration.

        @param api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
        @param model: Model name (defaults to TEXT_MODEL env var)
        @param timeout: Request timeout in seconds
        @param cost_tracker: Optional cost tracker (DIP: inject dependency)
        @param response_parser: Optional response parser for testing
        @raises OpenRouterConfigurationError: If API key or model is not provided
        """
        resolved_api_key = settings.openrouter_api_key if api_key is None else api_key
        resolved_model = settings.text_model if model is None else model

        if not resolved_api_key:
            raise OpenRouterConfigurationError(
                "OpenRouter API key is required. Set OPENROUTER_API_KEY environment variable "
                "or pass api_key parameter."
            )

        if not resolved_model:
            raise OpenRouterConfigurationError(
                "Model name is required. Set TEXT_MODEL environment variable "
                "or pass model parameter."
            )

        self.api_key = resolved_api_key
        self.model = resolved_model
        self.timeout = timeout
        self.max_retries = settings.openrouter_max_retries if max_retries is None else max_retries
        self.retry_backoff_base_seconds = (
            settings.openrouter_retry_backoff_base_seconds
            if retry_backoff_base_seconds is None
            else retry_backoff_base_seconds
        )
        self.retry_backoff_max_seconds = (
            settings.openrouter_retry_backoff_max_seconds
            if retry_backoff_max_seconds is None
            else retry_backoff_max_seconds
        )

        # Dependencies (DIP: injected or lazy-loaded)
        self._cost_tracker = cost_tracker
        self._response_parser = response_parser or ResponseParser()
        self._request_builder = RequestBuilder(self.api_key)
        self._session = requests.Session()

        logger.info(f"OpenRouter client initialized with model: {self.model}, timeout: {timeout}s")

    @property
    def cost_tracker(self) -> CostTrackerProtocol:
        """Get cost tracker (lazy-loaded for backwards compatibility)."""
        if self._cost_tracker is None:
            from apps.enrichment.utils.cost_calculator import get_global_cost_tracker

            self._cost_tracker = get_global_cost_tracker()
        return self._cost_tracker

    def _should_retry_status(self, status_code: int) -> bool:
        """Return True when an HTTP status should be retried."""
        return status_code in RETRYABLE_STATUS_CODES

    def _compute_backoff_seconds(self, attempt: int) -> float:
        """
        Compute exponential backoff with jitter.

        @param attempt: Zero-based attempt counter
        @return: Backoff duration in seconds
        """
        base = max(self.retry_backoff_base_seconds, 0.0)
        backoff = min(base * (2**attempt), self.retry_backoff_max_seconds)
        jitter = _SYSTEM_RANDOM.uniform(0.0, backoff * JITTER_MAX_FRACTION) if backoff > 0 else 0.0
        return backoff + jitter

    def _sleep_with_backoff(self, attempt: int, reason: str) -> None:
        """Sleep for computed backoff time with logging."""
        delay = self._compute_backoff_seconds(attempt)
        if delay <= 0:
            return
        logger.warning(f"Retrying OpenRouter request ({reason}) in {delay:.2f}s...")
        time.sleep(delay)

    async def _sleep_with_backoff_async(self, attempt: int, reason: str) -> None:
        """Async sleep for computed backoff time with logging."""
        delay = self._compute_backoff_seconds(attempt)
        if delay <= 0:
            return
        logger.warning(f"Retrying OpenRouter request ({reason}) in {delay:.2f}s...")
        await asyncio.sleep(delay)

    def generate_text(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        """
        Generate text response using OpenRouter API.

        @param query: Input text query for generation
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature (0.0 to 1.0)
        @param poster_id: Optional poster ID for cost tracking
        @param run_id: Optional run ID for cost tracking
        @param stage: Optional stage name for cost tracking
        @return: Generated text response
        @raises OpenRouterAPIError: If API request fails
        """
        if not query or not query.strip():
            logger.warning("Empty query provided to generate_text")
            return ""

        logger.info(f"Generating text with model {self.model} for query: {query[:50]}...")

        # Make API request
        response_data = self._make_request(query, max_tokens, temperature)

        # Parse response
        parsed = self._response_parser.parse(response_data)

        # Track cost
        self._track_cost(parsed, max_tokens, temperature, poster_id, run_id, stage)

        logger.info(
            f"Successfully generated {len(parsed.content)} characters "
            f"(tokens: {parsed.input_tokens} input + {parsed.output_tokens} output)"
        )

        return parsed.content

    async def generate_text_async(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        """
        Generate text response using OpenRouter API asynchronously.

        @param query: Input text query for generation
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature (0.0 to 1.0)
        @param poster_id: Optional poster ID for cost tracking
        @param run_id: Optional run ID for cost tracking
        @param stage: Optional stage name for cost tracking
        @return: Generated text response
        @raises OpenRouterAPIError: If API request fails
        """
        if not query or not query.strip():
            logger.warning("Empty query provided to generate_text_async")
            return ""

        logger.info(f"Generating text with model {self.model} for query: {query[:50]}...")

        response_data = await self._make_request_async(query, max_tokens, temperature)
        parsed = self._response_parser.parse(response_data)
        self._track_cost(parsed, max_tokens, temperature, poster_id, run_id, stage)

        logger.info(
            f"Successfully generated {len(parsed.content)} characters "
            f"(tokens: {parsed.input_tokens} input + {parsed.output_tokens} output)"
        )

        return parsed.content

    def generate_multimodal(
        self,
        prompt: str,
        base64_image: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        """
        Generate text response from image using OpenRouter multimodal API.

        @param prompt: Text prompt describing what to extract/analyze
        @param base64_image: Base64 encoded image data
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature (0.0 to 1.0)
        @param poster_id: Optional poster ID for cost tracking
        @param run_id: Optional run ID for cost tracking
        @param stage: Optional stage name for cost tracking
        @return: Generated text response
        @raises OpenRouterAPIError: If API request fails
        """
        if not prompt or not prompt.strip():
            logger.warning("Empty prompt provided to generate_multimodal")
            return ""

        if not base64_image:
            raise OpenRouterAPIError("base64_image is required for multimodal generation")

        logger.info(f"Generating multimodal response with model {self.model}")

        # Make API request with multimodal payload
        response_data = self._make_multimodal_request(prompt, base64_image, max_tokens, temperature)

        # Parse response
        parsed = self._response_parser.parse(response_data)

        # Track cost (with image count for accurate pricing)
        self._track_multimodal_cost(parsed, max_tokens, temperature, poster_id, run_id, stage)

        logger.info(
            f"Successfully generated {len(parsed.content)} characters from image "
            f"(tokens: {parsed.input_tokens} input + {parsed.output_tokens} output)"
        )

        return parsed.content

    def _make_multimodal_request(
        self,
        prompt: str,
        base64_image: str,
        max_tokens: int | None,
        temperature: float,
    ) -> dict[str, Any]:
        """
        Make HTTP request to OpenRouter API with multimodal payload.

        @param prompt: Text prompt
        @param base64_image: Base64 encoded image
        @param max_tokens: Maximum tokens to generate
        @param temperature: Sampling temperature
        @return: Raw API response data
        @raises OpenRouterAPIError: If request fails
        """
        headers = self._request_builder.build_headers()
        payload = self._request_builder.build_multimodal_payload(
            prompt, base64_image, self.model, max_tokens, temperature
        )

        last_error: str | None = None
        attempts = max(self.max_retries, 0) + 1

        for attempt in range(attempts):
            try:
                response = self._session.post(
                    OPENROUTER_API_URL,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )

                if response.status_code != HTTP_OK:
                    error_msg = (
                        "Multimodal API request failed with status "
                        f"{response.status_code}: {response.text}"
                    )
                    last_error = error_msg
                    logger.error(error_msg)
                    if attempt < attempts - 1 and self._should_retry_status(response.status_code):
                        self._sleep_with_backoff(attempt, f"HTTP {response.status_code}")
                        continue
                    raise OpenRouterAPIError(error_msg)

                try:
                    return response.json()
                except json.JSONDecodeError as e:
                    error_msg = f"Invalid JSON response from multimodal API: {e}"
                    last_error = error_msg
                    logger.error(error_msg)
                    if attempt < attempts - 1:
                        self._sleep_with_backoff(attempt, "invalid_json")
                        continue
                    raise OpenRouterAPIError(error_msg) from e

            except requests.exceptions.Timeout:
                last_error = f"Multimodal API request timeout ({self.timeout}s)"
                logger.error(last_error)
                if attempt < attempts - 1:
                    self._sleep_with_backoff(attempt, "timeout")
                    continue
                raise OpenRouterAPIError(last_error) from None

            except requests.exceptions.RequestException as e:
                last_error = f"Multimodal API request failed: {e}"
                logger.error(last_error)
                if attempt < attempts - 1:
                    self._sleep_with_backoff(attempt, "request_exception")
                    continue
                raise OpenRouterAPIError(last_error) from e

        raise OpenRouterAPIError(last_error or "Multimodal API request failed")

    def _track_multimodal_cost(
        self,
        parsed: ParsedResponse,
        max_tokens: int | None,
        temperature: float,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> None:
        """
        Track multimodal API call cost.

        @param parsed: Parsed response with usage data
        @param max_tokens: Max tokens setting used
        @param temperature: Temperature setting used
        @param poster_id: Optional poster ID
        @param run_id: Optional run ID
        @param stage: Optional stage name
        """
        from apps.enrichment.utils.cost_calculator import APIProvider, CostCalculationError

        try:
            # Use actual cost from OpenRouter if available
            if parsed.actual_cost > 0:
                cost = parsed.actual_cost
                logger.debug(f"Using actual cost from OpenRouter: ${cost:.6f}")
            else:
                # Fallback to calculation (include 1 image)
                cost = self.cost_tracker.calculate_openrouter_cost(
                    model=self.model,
                    input_tokens=parsed.input_tokens,
                    output_tokens=parsed.output_tokens,
                    images=1,
                )
                logger.debug(f"Calculated multimodal cost: ${cost:.6f}")

            self.cost_tracker.track_api_call(
                provider=APIProvider.OPENROUTER,
                cost=cost,
                metadata={
                    "model": self.model,
                    "input_tokens": parsed.input_tokens,
                    "output_tokens": parsed.output_tokens,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "actual_cost": parsed.actual_cost,
                    "generation_id": parsed.generation_id,
                    "operation": "multimodal_vision",
                    "images": 1,
                },
                success=True,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

        except CostCalculationError as e:
            logger.error(f"Failed to calculate multimodal cost: {e}")
            raise

    def _make_request(
        self,
        query: str,
        max_tokens: int | None,
        temperature: float,
    ) -> dict[str, Any]:
        """
        Make HTTP request to OpenRouter API.

        @param query: Input text query
        @param max_tokens: Maximum tokens to generate
        @param temperature: Sampling temperature
        @return: Raw API response data
        @raises OpenRouterAPIError: If request fails
        """
        headers = self._request_builder.build_headers()
        payload = self._request_builder.build_payload(query, self.model, max_tokens, temperature)

        last_error: str | None = None
        attempts = max(self.max_retries, 0) + 1

        for attempt in range(attempts):
            try:
                response = self._session.post(
                    OPENROUTER_API_URL,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )

                if response.status_code != HTTP_OK:
                    error_msg = (
                        f"API request failed with status {response.status_code}: {response.text}"
                    )
                    last_error = error_msg
                    logger.error(error_msg)
                    if attempt < attempts - 1 and self._should_retry_status(response.status_code):
                        self._sleep_with_backoff(attempt, f"HTTP {response.status_code}")
                        continue
                    raise OpenRouterAPIError(error_msg)

                try:
                    return response.json()
                except json.JSONDecodeError as e:
                    error_msg = f"Invalid JSON response from API: {e}"
                    last_error = error_msg
                    logger.error(error_msg)
                    if attempt < attempts - 1:
                        self._sleep_with_backoff(attempt, "invalid_json")
                        continue
                    raise OpenRouterAPIError(error_msg) from e

            except requests.exceptions.Timeout:
                last_error = f"API request timeout ({self.timeout}s)"
                logger.error(last_error)
                if attempt < attempts - 1:
                    self._sleep_with_backoff(attempt, "timeout")
                    continue
                raise OpenRouterAPIError(last_error) from None

            except requests.exceptions.RequestException as e:
                last_error = f"API request failed: {e}"
                logger.error(last_error)
                if attempt < attempts - 1:
                    self._sleep_with_backoff(attempt, "request_exception")
                    continue
                raise OpenRouterAPIError(last_error) from e

        raise OpenRouterAPIError(last_error or "API request failed")

    async def _make_request_async(
        self,
        query: str,
        max_tokens: int | None,
        temperature: float,
    ) -> dict[str, Any]:
        """
        Make async HTTP request to OpenRouter API.

        @param query: Input text query
        @param max_tokens: Maximum tokens to generate
        @param temperature: Sampling temperature
        @return: Raw API response data
        @raises OpenRouterAPIError: If request fails
        """
        headers = self._request_builder.build_headers()
        payload = self._request_builder.build_payload(query, self.model, max_tokens, temperature)

        last_error: str | None = None
        attempts = max(self.max_retries, 0) + 1

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(attempts):
                try:
                    response = await client.post(
                        OPENROUTER_API_URL,
                        headers=headers,
                        json=payload,
                    )

                    if response.status_code != HTTP_OK:
                        error_msg = f"API request failed with status {response.status_code}: {response.text}"
                        last_error = error_msg
                        logger.error(error_msg)
                        if attempt < attempts - 1 and self._should_retry_status(
                            response.status_code
                        ):
                            await self._sleep_with_backoff_async(
                                attempt, f"HTTP {response.status_code}"
                            )
                            continue
                        raise OpenRouterAPIError(error_msg)

                    try:
                        return response.json()
                    except ValueError as e:
                        error_msg = f"Invalid JSON response from API: {e}"
                        last_error = error_msg
                        logger.error(error_msg)
                        if attempt < attempts - 1:
                            await self._sleep_with_backoff_async(attempt, "invalid_json")
                            continue
                        raise OpenRouterAPIError(error_msg) from e

                except httpx.TimeoutException:
                    last_error = f"API request timeout ({self.timeout}s)"
                    logger.error(last_error)
                    if attempt < attempts - 1:
                        await self._sleep_with_backoff_async(attempt, "timeout")
                        continue
                    raise OpenRouterAPIError(last_error) from None

                except httpx.RequestError as e:
                    last_error = f"API request failed: {e}"
                    logger.error(last_error)
                    if attempt < attempts - 1:
                        await self._sleep_with_backoff_async(attempt, "request_exception")
                        continue
                    raise OpenRouterAPIError(last_error) from e

        raise OpenRouterAPIError(last_error or "API request failed")

    def _track_cost(
        self,
        parsed: ParsedResponse,
        max_tokens: int | None,
        temperature: float,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> None:
        """
        Track API call cost.

        @param parsed: Parsed response with usage data
        @param max_tokens: Max tokens setting used
        @param temperature: Temperature setting used
        @param poster_id: Optional poster ID
        @param run_id: Optional run ID
        @param stage: Optional stage name
        """
        from apps.enrichment.utils.cost_calculator import APIProvider, CostCalculationError

        try:
            # Use actual cost from OpenRouter if available
            if parsed.actual_cost > 0:
                cost = parsed.actual_cost
                logger.debug(f"Using actual cost from OpenRouter: ${cost:.6f}")
            else:
                # Fallback to calculation
                cost = self.cost_tracker.calculate_openrouter_cost(
                    model=self.model,
                    input_tokens=parsed.input_tokens,
                    output_tokens=parsed.output_tokens,
                    images=0,
                )
                logger.debug(f"Calculated cost: ${cost:.6f}")

            self.cost_tracker.track_api_call(
                provider=APIProvider.OPENROUTER,
                cost=cost,
                metadata={
                    "model": self.model,
                    "input_tokens": parsed.input_tokens,
                    "output_tokens": parsed.output_tokens,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "actual_cost": parsed.actual_cost,
                    "generation_id": parsed.generation_id,
                    "operation": "generate_text",
                },
                success=True,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

        except CostCalculationError as e:
            logger.error(f"Failed to calculate cost: {e}")
            raise


# =============================================================================
# Convenience function for simple usage
# =============================================================================


def generate_text(query: str, model: str | None = None) -> str:
    """
    Convenience function for simple text generation.

    @param query: Input text query for generation
    @param model: Optional model override (defaults to TEXT_MODEL env var)
    @return: Generated text response
    @raises OpenRouterError: If generation fails
    """
    client = OpenRouterClient(model=model)
    return client.generate_text(query)
