"""
OpenRouter API Utility - Simple LLM Text Generation

Purpose:
    Standalone utility for making OpenRouter API calls to generate text responses
    from various language models. Provides a clean interface for text generation
    with comprehensive error handling and environment-based configuration.

Example Usage:
    from local_pulse.integrations.openrouter.client import OpenRouterClient

    client = OpenRouterClient()
    response = client.generate_text("Explain quantum computing in simple terms")
    print(response)
"""

import asyncio
import json
import logging
import random
import time
from typing import Any

import httpx
import requests

from local_pulse.integrations.openrouter.models import (
    OpenRouterAPIError,
    OpenRouterConfigurationError,
    ParsedResponse,
    ResponseParser,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

# Constants
OPENROUTER_API_URL = settings.openrouter_api_url
DEFAULT_TIMEOUT_SECONDS = 30.0
JITTER_MAX_FRACTION = 0.25
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
_SYSTEM_RANDOM = random.SystemRandom()


# =============================================================================
# Request builder functions
# =============================================================================


def build_headers(api_key: str) -> dict[str, str]:
    """Build request headers for OpenRouter API."""
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/local-pulse/local-pulse",
        "X-Title": "Local Pulse Event Analysis",
    }


def build_payload(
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
# Error helpers (module-level)
# =============================================================================


def _can_retry(attempt: int, attempts: int, *, retryable: bool = True) -> bool:
    return retryable and attempt < attempts - 1


def _status_error_message(
    *,
    request_label: str,
    status_code: int,
    response_text: str,
) -> str:
    return f"{request_label} request failed with status {status_code}: {response_text}"


def _request_exception_error_message(
    *,
    request_label: str,
    error: Exception,
) -> str:
    return f"{request_label} request failed: {error}"


def _invalid_json_error_message(*, request_label: str, error: Exception) -> str:
    return f"Invalid JSON response from {request_label.lower()}: {error}"


class _RetryableRequestError(Exception):
    """Internal exception carrying retry instructions for a failed attempt."""

    def __init__(self, message: str, *, retry_reason: str, retryable: bool) -> None:
        super().__init__(message)
        self.retry_reason = retry_reason
        self.retryable = retryable


# =============================================================================
# OpenRouter Client - Orchestrates API calls
# =============================================================================


class OpenRouterClient:
    """
    OpenRouter API client for text generation.

    Provides a simple interface to query OpenRouter's LLM models and retrieve
    generated text responses with proper error handling.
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
        cost_tracker: Any | None = None,
        response_parser: ResponseParser | None = None,
    ) -> None:
        """
        Initialize OpenRouter client with API configuration.

        @param api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
        @param model: Model name (defaults to TEXT_MODEL env var)
        @param timeout: Request timeout in seconds
        @param cost_tracker: Optional cost tracker (inject dependency)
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

        # Dependencies (injected, not lazy-loaded)
        if cost_tracker is None:
            from local_pulse.pipeline.metrics.cost_tracker import get_global_cost_tracker

            cost_tracker = get_global_cost_tracker()
        self.cost_tracker: Any = cost_tracker
        self._response_parser = response_parser or ResponseParser()
        self._session = requests.Session()

        logger.info(f"OpenRouter client initialized with model: {self.model}, timeout: {timeout}s")

    def close(self) -> None:
        """Close the underlying HTTP session to release connections."""
        self._session.close()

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

    def _request_attempts(self) -> int:
        return max(self.max_retries, 0) + 1

    def _timeout_error_message(self, *, request_label: str) -> str:
        return f"{request_label} request timeout ({self.timeout}s)"

    def _parse_response_payload(
        self,
        *,
        status_code: int,
        response_text: str,
        json_loader: Any,
        request_label: str,
        invalid_json_label: str,
        json_error_types: tuple[type[Exception], ...],
    ) -> dict[str, Any]:
        if status_code != 200:  # noqa: PLR2004
            raise _RetryableRequestError(
                _status_error_message(
                    request_label=request_label,
                    status_code=status_code,
                    response_text=response_text,
                ),
                retry_reason=f"HTTP {status_code}",
                retryable=self._should_retry_status(status_code),
            )

        try:
            return json_loader()
        except json_error_types as exc:
            raise _RetryableRequestError(
                _invalid_json_error_message(
                    request_label=request_label,
                    error=exc,
                ),
                retry_reason=invalid_json_label,
                retryable=True,
            ) from exc

    def _finalize_text_generation(
        self,
        *,
        response_data: dict[str, Any],
        max_tokens: int | None,
        temperature: float,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> str:
        parsed = self._response_parser.parse(response_data)
        self._track_cost_common(
            parsed,
            max_tokens,
            temperature,
            poster_id,
            run_id,
            stage,
            operation="generate_text",
            images=0,
        )
        logger.info(
            f"Successfully generated {len(parsed.content)} characters "
            f"(tokens: {parsed.input_tokens} input + {parsed.output_tokens} output)"
        )
        return parsed.content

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

        response_data = self._make_request(query, max_tokens, temperature)
        return self._finalize_text_generation(
            response_data=response_data,
            max_tokens=max_tokens,
            temperature=temperature,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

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
        return self._finalize_text_generation(
            response_data=response_data,
            max_tokens=max_tokens,
            temperature=temperature,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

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
        self._track_cost_common(
            parsed,
            max_tokens,
            temperature,
            poster_id,
            run_id,
            stage,
            operation="multimodal_vision",
            images=1,
        )

        logger.info(
            f"Successfully generated {len(parsed.content)} characters from image "
            f"(tokens: {parsed.input_tokens} input + {parsed.output_tokens} output)"
        )

        return parsed.content

    async def generate_multimodal_async(
        self,
        prompt: str,
        base64_image: str,
        max_tokens: int | None = None,
        temperature: float = 0.7,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        """Async variant of :meth:`generate_multimodal`.

        Used by the synchronous publish path so the safety NSFW image check
        can run alongside the text moderator via ``asyncio.gather``.
        """
        if not prompt or not prompt.strip():
            logger.warning("Empty prompt provided to generate_multimodal_async")
            return ""

        if not base64_image:
            raise OpenRouterAPIError("base64_image is required for multimodal generation")

        logger.info(f"Generating multimodal response with model {self.model} (async)")

        payload = build_multimodal_payload(
            prompt, base64_image, self.model, max_tokens, temperature
        )
        response_data = await self._make_request_with_payload_async(
            payload,
            request_label="Multimodal API",
            invalid_json_label="invalid_json",
        )

        parsed = self._response_parser.parse(response_data)
        self._track_cost_common(
            parsed,
            max_tokens,
            temperature,
            poster_id,
            run_id,
            stage,
            operation="multimodal_vision",
            images=1,
        )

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
        payload = build_multimodal_payload(
            prompt, base64_image, self.model, max_tokens, temperature
        )
        return self._make_request_with_payload(
            payload,
            request_label="Multimodal API",
            invalid_json_label="invalid_json",
        )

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
        payload = build_payload(query, self.model, max_tokens, temperature)
        return self._make_request_with_payload(
            payload,
            request_label="API",
            invalid_json_label="invalid_json",
        )

    def _make_request_with_payload(
        self,
        payload: dict[str, Any],
        *,
        request_label: str,
        invalid_json_label: str,
    ) -> dict[str, Any]:
        headers = build_headers(self.api_key)
        last_error: str | None = None
        attempts = self._request_attempts()

        for attempt in range(attempts):
            try:
                response = self._session.post(
                    OPENROUTER_API_URL,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )
                return self._parse_response_payload(
                    status_code=response.status_code,
                    response_text=response.text,
                    json_loader=response.json,
                    request_label=request_label,
                    invalid_json_label=invalid_json_label,
                    json_error_types=(json.JSONDecodeError,),
                )
            except _RetryableRequestError as exc:
                last_error = str(exc)
                logger.error(last_error)
                if _can_retry(attempt, attempts, retryable=exc.retryable):
                    self._sleep_with_backoff(attempt, exc.retry_reason)
                    continue
                raise OpenRouterAPIError(last_error) from None

            except requests.exceptions.Timeout:
                last_error = self._timeout_error_message(request_label=request_label)
                logger.error(last_error)
                if _can_retry(attempt, attempts):
                    self._sleep_with_backoff(attempt, "timeout")
                    continue
                raise OpenRouterAPIError(last_error) from None

            except requests.exceptions.RequestException as exc:
                last_error = _request_exception_error_message(
                    request_label=request_label,
                    error=exc,
                )
                logger.error(last_error)
                if _can_retry(attempt, attempts):
                    self._sleep_with_backoff(attempt, "request_exception")
                    continue
                raise OpenRouterAPIError(last_error) from exc

        raise OpenRouterAPIError(last_error or f"{request_label} request failed")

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
        payload = build_payload(query, self.model, max_tokens, temperature)
        return await self._make_request_with_payload_async(
            payload,
            request_label="API",
            invalid_json_label="invalid_json",
        )

    async def _make_request_with_payload_async(
        self,
        payload: dict[str, Any],
        *,
        request_label: str,
        invalid_json_label: str,
    ) -> dict[str, Any]:
        headers = build_headers(self.api_key)
        last_error: str | None = None
        attempts = self._request_attempts()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(attempts):
                try:
                    response = await client.post(
                        OPENROUTER_API_URL,
                        headers=headers,
                        json=payload,
                    )
                    return self._parse_response_payload(
                        status_code=response.status_code,
                        response_text=response.text,
                        json_loader=response.json,
                        request_label=request_label,
                        invalid_json_label=invalid_json_label,
                        json_error_types=(ValueError,),
                    )
                except _RetryableRequestError as exc:
                    last_error = str(exc)
                    logger.error(last_error)
                    if _can_retry(attempt, attempts, retryable=exc.retryable):
                        await self._sleep_with_backoff_async(attempt, exc.retry_reason)
                        continue
                    raise OpenRouterAPIError(last_error) from None

                except httpx.TimeoutException:
                    last_error = self._timeout_error_message(request_label=request_label)
                    logger.error(last_error)
                    if _can_retry(attempt, attempts):
                        await self._sleep_with_backoff_async(attempt, "timeout")
                        continue
                    raise OpenRouterAPIError(last_error) from None

                except httpx.RequestError as exc:
                    last_error = _request_exception_error_message(
                        request_label=request_label,
                        error=exc,
                    )
                    logger.error(last_error)
                    if _can_retry(attempt, attempts):
                        await self._sleep_with_backoff_async(attempt, "request_exception")
                        continue
                    raise OpenRouterAPIError(last_error) from exc

        raise OpenRouterAPIError(last_error or f"{request_label} request failed")

    def _track_cost_common(
        self,
        parsed: ParsedResponse,
        max_tokens: int | None,
        temperature: float,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
        *,
        operation: str,
        images: int,
    ) -> None:
        """Track API call cost, resolving actual vs calculated cost inline."""
        from local_pulse.integrations.extractors.base import ExtractorCostTracker
        from local_pulse.pipeline.metrics.cost_calculator_core import (
            APIProvider,
            CostCalculationError,
        )

        # Resolve cost: prefer actual cost from API response
        if parsed.actual_cost > 0:
            logger.debug("Using actual cost from OpenRouter: $%.6f", parsed.actual_cost)
            cost = parsed.actual_cost
        else:
            try:
                cost = self.cost_tracker.calculate_openrouter_cost(
                    model=self.model,
                    input_tokens=parsed.input_tokens,
                    output_tokens=parsed.output_tokens,
                    images=images,
                )
            except CostCalculationError:
                logger.error("Failed to calculate cost")
                raise
            logger.debug("Calculated cost: $%.6f", cost)

        # Build metadata
        metadata = {
            "model": self.model,
            "input_tokens": parsed.input_tokens,
            "output_tokens": parsed.output_tokens,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "actual_cost": parsed.actual_cost,
            "generation_id": parsed.generation_id,
            "images": images,
            "operation": operation,
        }

        tracking_helper = ExtractorCostTracker(
            provider=APIProvider.OPENROUTER,
            cost_tracker=self.cost_tracker,
        )
        tracking_helper.track_api_call(
            operation=operation,
            cost=cost,
            duration_ms=0.0,
            success=True,
            metadata=metadata,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
