"""
OpenRouter API Utility - Simple LLM Text Generation

Purpose:
    Standalone utility for making OpenRouter API calls to generate text responses
    from various language models. Provides a clean interface for text generation
    with comprehensive error handling and environment-based configuration.

Critical Components:
    - OpenRouterClient: Main class handling API communication and response processing
    - generate_text(): Primary method for text generation with model selection
    - Environment-based configuration using python-dotenv
    - Comprehensive error handling with custom exception hierarchy

Navigation Guide:
    1. Start with OpenRouterClient.generate_text() for main functionality
    2. Configuration loaded from .env file (OPENROUTER_API_KEY, TEXT_MODEL required)
    3. Error handling covers API failures, configuration issues, and network problems
    4. Response structure returns generated text string directly

Design Decisions:
    - Simple functional approach following codebase patterns
    - Synchronous API calls using requests for consistency with project patterns
    - Environment-based model configuration for flexibility
    - Comprehensive logging for debugging and monitoring
    - Graceful error handling with informative error messages
    - Memory-safe and performant implementation

Dependencies:
    - Used by: Text generation workflows, LLM processing pipelines
    - Depends on: requests, python-dotenv, logging
    - External: OpenRouter API service (requires API key)

Example Usage:
    from apps.enrichment.core.openrouter import OpenRouterClient

    client = OpenRouterClient()
    response = client.generate_text("Explain quantum computing in simple terms")
    print(response)

Performance Notes:
    - API response time: ~1-5 seconds depending on model and query complexity
    - Rate limits: Depends on OpenRouter API plan and selected model
    - Memory usage: <5MB per request
    - Timeout: 30 seconds for API requests
"""

import logging
import os
from typing import Any, Optional

import requests
from dotenv import load_dotenv

from apps.enrichment.utils.cost_calculator import (
    APIProvider,
    CostCalculationError,
    get_global_cost_tracker,
)
from apps.shared.constants import HTTP_OK

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_TIMEOUT_SECONDS = 30.0


class OpenRouterError(Exception):
    """Base exception for OpenRouter API related errors."""

    pass


class OpenRouterConfigurationError(OpenRouterError):
    """Raised when OpenRouter API configuration is invalid."""

    pass


class OpenRouterAPIError(OpenRouterError):
    """Raised when OpenRouter API request fails."""

    pass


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
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ):
        """
        Initialize OpenRouter client with API configuration.

        @param api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
        @type api_key: Optional[str]
        @param model: Model name (defaults to TEXT_MODEL env var)
        @type model: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        @raises: OpenRouterConfigurationError if API key or model is not provided
        """
        resolved_api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        resolved_model = model or os.getenv("TEXT_MODEL")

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

        self.session = requests.Session()

        # Initialize cost tracking
        self.cost_tracker = get_global_cost_tracker()

        logger.info(f"OpenRouter client initialized with model: {self.model}, timeout: {timeout}s")

    def generate_text(
        self,
        query: str,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> str:
        """
        Generate text response using OpenRouter API.

        @param query: Input text query for generation
        @type query: str
        @param max_tokens: Maximum tokens to generate (None = no limit, use model default)
        @type max_tokens: Optional[int]
        @param temperature: Sampling temperature (0.0 to 1.0)
        @type temperature: float
        @return: Generated text response
        @rtype: str
        @raises: OpenRouterAPIError if API request fails
        @raises: OpenRouterConfigurationError if configuration is invalid
        """
        if not query or not query.strip():
            logger.warning("Empty query provided to generate_text")
            return ""

        headers = self._build_request_headers()
        payload = self._build_request_payload(query, max_tokens, temperature)

        logger.info(f"Generating text with model {self.model} for query: {query[:50]}...")

        try:
            response = self.session.post(
                OPENROUTER_BASE_URL, headers=headers, json=payload, timeout=self.timeout
            )

            if response.status_code != HTTP_OK:
                error_msg = (
                    f"API request failed with status {response.status_code}: {response.text}"
                )
                logger.error(error_msg)
                raise OpenRouterAPIError(error_msg)

            data = response.json()
            generated_text = self._parse_response(data)

            # Extract actual usage data from OpenRouter response
            usage_data = data.get("usage", {})
            actual_input_tokens = usage_data.get("prompt_tokens", 0)
            actual_output_tokens = usage_data.get("completion_tokens", 0)
            actual_cost = usage_data.get("total_cost", 0.0)  # OpenRouter provides actual cost

            # Calculate and track cost using actual data
            try:
                # Use actual cost from OpenRouter if available, otherwise calculate
                if actual_cost > 0:
                    cost = actual_cost
                    logger.info(f"Using actual cost from OpenRouter: ${cost:.6f}")
                else:
                    # Fallback to calculation if cost not provided
                    cost = self.cost_tracker.calculate_openrouter_cost(
                        model=self.model,
                        input_tokens=actual_input_tokens,
                        output_tokens=actual_output_tokens,
                        images=0,
                    )
                    logger.info(f"Calculated cost: ${cost:.6f}")

                # Track the API call with actual token data
                self.cost_tracker.track_api_call(
                    provider=APIProvider.OPENROUTER,
                    cost=cost,
                    metadata={
                        "model": self.model,
                        "input_tokens": actual_input_tokens,
                        "output_tokens": actual_output_tokens,
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "actual_cost": actual_cost,
                        "generation_id": data.get("id", "unknown"),
                        "operation": "generate_text",
                    },
                    success=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

                logger.info(
                    f"Successfully generated {len(generated_text)} characters "
                    f"(tokens: {actual_input_tokens} input + {actual_output_tokens} output, cost: ${cost:.6f})"
                )

            except CostCalculationError as e:
                logger.error(f"Failed to calculate cost: {e}")
                raise

            return generated_text

        except requests.exceptions.Timeout:
            error_msg = f"API request timeout ({self.timeout}s) for query: {query[:30]}..."
            logger.error(error_msg)
            raise OpenRouterAPIError(error_msg) from None

        except requests.exceptions.RequestException as e:
            error_msg = f"API request failed for query '{query[:30]}...': {e}"
            logger.error(error_msg)
            raise OpenRouterAPIError(error_msg) from e

        except Exception as e:
            error_msg = f"Unexpected error generating text for query '{query[:30]}...': {e}"
            logger.exception(error_msg)
            raise OpenRouterAPIError(error_msg) from e

    def _build_request_headers(self) -> dict[str, str]:
        """
        Build request headers for OpenRouter API.

        @return: HTTP headers dictionary
        @rtype: Dict[str, str]
        """
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/local-pulse/local-pulse",
            "X-Title": "Local Pulse Event Analysis",
        }

    def _build_request_payload(
        self, query: str, max_tokens: Optional[int], temperature: float
    ) -> dict[str, Any]:
        """
        Build request payload for OpenRouter API.

        @param query: Input text query
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature
        @return: Request payload dictionary
        @rtype: Dict[str, Any]
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": query}],
            "temperature": temperature,
            "stream": False,
            "usage": {"include": True},
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        return payload

    def _parse_response(self, response_data: dict[str, Any]) -> str:
        """
        Parse OpenRouter API response and extract generated text.

        @param response_data: Raw API response data
        @type response_data: Dict[str, Any]
        @return: Generated text content
        @rtype: str
        @raises: OpenRouterAPIError if response format is invalid
        """
        try:
            choices = response_data.get("choices", [])
            if not choices:
                raise OpenRouterAPIError("No choices found in API response")

            message = choices[0].get("message", {})
            content = message.get("content", "")

            if not content:
                logger.warning("Empty content received from OpenRouter API")
                return ""

            return content.strip()

        except (KeyError, IndexError, TypeError) as e:
            error_msg = f"Invalid response format from OpenRouter API: {e}"
            logger.error(f"{error_msg}. Response data: {response_data}")
            raise OpenRouterAPIError(error_msg) from e


# Convenience function for simple usage
def generate_text(query: str, model: Optional[str] = None) -> str:
    """
    Convenience function for simple text generation.

    @param query: Input text query for generation
    @type query: str
    @param model: Optional model override (defaults to MULTIMODAL_MODEL env var)
    @type model: Optional[str]
    @return: Generated text response
    @rtype: str
    @raises: OpenRouterError if generation fails
    """
    client = OpenRouterClient(model=model)
    return client.generate_text(query)
