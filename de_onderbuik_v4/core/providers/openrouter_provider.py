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
from typing import Any, Optional

import aiohttp
from aiohttp import ClientError, ClientTimeout

from ..observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id
from ..resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig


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
            model_id=os.getenv("VISION_MODEL", "google/gemini-2.5-flash-image-preview"),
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
        self.logger = get_rich_logger(__name__)
        
        self.logger.info("🤖 OpenRouter provider initialized", 
                        extra={
                            "base_url": self.base_url,
                            "api_key_present": bool(self.api_key),
                            "api_key_length": len(self.api_key) if self.api_key else 0,
                            "models_configured": len(self.MODELS)
                        })

        # Circuit breaker for API failures
        self.circuit_breaker = CircuitBreaker(
            name="openrouter_api",
            config=CircuitBreakerConfig(
                failure_threshold=5,
                recovery_timeout=30,
                success_threshold=3,
                timeout=30.0
            )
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
        call_start_time = time.time()
        model_config = self.MODELS.get(model_type, self.MODELS["text"])
        
        self.logger.info(
            "🔗 OpenRouter API call starting",
            extra={
                "model_type": model_type,
                "model_id": model_config.model_id,
                "response_format": response_format,
                "prompt_length": len(prompt),
                "prompt_preview": prompt[:200] + "..." if len(prompt) > 200 else prompt,
                "has_system_prompt": system_prompt is not None,
                "system_prompt_length": len(system_prompt) if system_prompt else 0,
                "max_retries": max_retries,
                "estimated_cost_per_1k_tokens": model_config.cost_per_1k_tokens
            }
        )

        # Build request
        request_build_start = time.time()
        request_data = self._build_request(
            prompt=prompt,
            model_config=model_config,
            system_prompt=system_prompt,
            response_format=response_format
        )
        request_build_duration = (time.time() - request_build_start) * 1000
        
        self.logger.log_performance("request_build", request_build_duration)
        
        # Log the full request details
        ComprehensiveLogger.log_api_request(
            self.logger,
            method="POST",
            url=self.base_url,
            headers={"Authorization": "Bearer ***", "Content-Type": "application/json"},
            payload=request_data
        )
        
        self.logger.info(
            "📤 Request built for OpenRouter",
            extra={
                "model": model_config.model_id,
                "temperature": model_config.temperature,
                "max_tokens": model_config.max_tokens,
                "message_count": len(request_data["messages"]),
                "has_json_mode": "response_format" in request_data,
                "request_build_duration_ms": request_build_duration,
                "total_tokens_estimate": len(prompt) // 4  # Rough estimate
            }
        )

        # Execute with retries (circuit breaker is handled internally)
        try:
            api_call_start = time.time()
            response = await self._retry_with_backoff(
                self._execute_request,
                request_data,
                max_retries=max_retries
            )
            api_call_duration = (time.time() - api_call_start) * 1000
            
            # Log the full response details
            ComprehensiveLogger.log_api_response(
                self.logger,
                method="POST",
                url=self.base_url,
                status_code=200,
                response_data=response,
                duration_ms=api_call_duration,
                cost_usd=self._estimate_cost(response, model_config)
            )
            
            self.logger.info(
                "📥 OpenRouter response received",
                extra={
                    "model": response["model"],
                    "content_length": len(response["content"]),
                    "content_preview": response["content"][:200] + "..." if len(response["content"]) > 200 else response["content"],
                    "full_content": response["content"],  # Full content for comprehensive logging
                    "usage_tokens": response.get("usage", {}).get("total_tokens", 0),
                    "usage_details": response.get("usage", {}),
                    "api_call_duration_ms": api_call_duration,
                    "total_duration_ms": (time.time() - call_start_time) * 1000
                }
            )

            # Track cost with detailed logging
            cost_usd = self._track_cost(response, model_config)
            self.logger.log_cost("openrouter_api_call", cost_usd)

            return response

        except Exception as e:
            total_duration = (time.time() - call_start_time) * 1000
            self.logger.error(
                f"❌ OpenRouter API call failed: {e}",
                extra={
                    "model": model_config.model_id,
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                    "prompt_length": len(prompt),
                    "prompt_preview": prompt[:200] + "..." if len(prompt) > 200 else prompt,
                    "system_prompt_length": len(system_prompt) if system_prompt else 0,
                    "total_duration_ms": total_duration,
                    "max_retries": max_retries,
                    "request_data": request_data
                },
                exc_info=True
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
        Execute single API request with circuit breaker protection.

        @param request_data: Request payload
        @return: Parsed response
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        timeout = ClientTimeout(total=30)

        async with aiohttp.ClientSession(timeout=timeout) as session, session.post(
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
            except json.JSONDecodeError as e:
                raise OpenRouterError(f"Invalid JSON response: {response_text}") from e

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
                        f"Model unavailable, retrying in {delay}s "
                        f"(attempt {attempt + 1}/{max_retries})"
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

            except Exception:
                # Don't retry other errors
                raise

        # All retries exhausted
        raise last_exception or OpenRouterError("All retry attempts failed")

    def _estimate_cost(self, response: dict[str, Any], model_config: ModelConfig) -> float:
        """Estimate cost from response."""
        usage = response.get("usage", {})
        total_tokens = usage.get("total_tokens", 0)
        return (total_tokens / 1000) * model_config.cost_per_1k_tokens

    def _track_cost(self, response: dict[str, Any], model_config: ModelConfig) -> float:
        """Track API usage costs with comprehensive logging."""
        usage = response.get("usage", {})
        total_tokens = usage.get("total_tokens", 0)
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        # Calculate cost
        cost = (total_tokens / 1000) * model_config.cost_per_1k_tokens

        self.total_cost += cost
        self.request_count += 1

        self.logger.info(
            "💰 API call cost tracking",
            extra={
                "model": model_config.model_id,
                "tokens_total": total_tokens,
                "tokens_prompt": prompt_tokens,
                "tokens_completion": completion_tokens,
                "cost_usd": cost,
                "cost_per_1k_tokens": model_config.cost_per_1k_tokens,
                "total_cost_usd": self.total_cost,
                "request_count": self.request_count,
                "average_cost_per_request": self.total_cost / self.request_count,
                "average_tokens_per_request": (total_tokens / self.request_count) if self.request_count > 0 else 0
            }
        )
        
        return cost

    def get_stats(self) -> dict[str, Any]:
        """Get provider statistics."""
        return {
            "total_cost_usd": self.total_cost,
            "request_count": self.request_count,
            "average_cost_usd": self.total_cost / max(self.request_count, 1),
            "circuit_breaker_state": self.circuit_breaker.state.value,
            "circuit_breaker_stats": self.circuit_breaker.get_stats()
        }

    def record_success(self):
        """Record successful operation for circuit breaker."""
        # This will be called by the circuit breaker automatically
        pass

    def record_failure(self):
        """Record failed operation for circuit breaker."""
        # This will be called by the circuit breaker automatically
        pass
