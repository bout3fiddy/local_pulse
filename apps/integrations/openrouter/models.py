"""
OpenRouter API Models and Parsing Helpers.

Defines response payload models, parser, and OpenRouter-specific exceptions.
"""

import logging
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

logger = logging.getLogger(__name__)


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

    def __init__(self, *, allow_empty_content: bool = False) -> None:
        self._allow_empty_content = allow_empty_content

    def parse(
        self,
        response_data: dict[str, Any],
        *,
        allow_empty_content: bool | None = None,
    ) -> ParsedResponse:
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
        normalized_content = content.strip()
        allow_empty = (
            self._allow_empty_content if allow_empty_content is None else allow_empty_content
        )
        if not normalized_content and not allow_empty:
            raise OpenRouterAPIError("Empty content received from OpenRouter API")
        if not normalized_content:
            logger.warning("Empty content received from OpenRouter API (allow_empty_content=True)")

        usage = parsed.usage

        return ParsedResponse(
            content=normalized_content,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            actual_cost=usage.total_cost,
            generation_id=parsed.id or "unknown",
        )
