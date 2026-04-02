"""
Response Parser - LLM Response Parsing Utilities

Purpose:
    Parses LLM responses containing JSON data, handling common patterns like
    markdown code fences, JSON extraction, and error recovery.

Design Principles:
    - DRY: Consolidates parsing logic for enrichment responses
    - SRP: Single responsibility - parse LLM responses to structured data
    - Reusable: Can be used by any LLM-based processor
"""

import logging
import re
from typing import Any, TypeAlias, cast

from local_pulse.pipeline.enrichment.constants import CODE_BLOCK_MIN_LINES
from local_pulse.pipeline.enrichment.utils.json_utils import safe_json_loads
from local_pulse.pipeline.enrichment.utils.llm_schema import (
    log_organizer_agent_anomalies,
    normalize_organizer_agent_response,
)
from local_pulse.pipeline.enrichment.utils.metrics import increment_metric

logger = logging.getLogger(__name__)

JsonPattern: TypeAlias = tuple[re.Pattern[str], int]
_JSON_PATTERN_FLAGS = re.DOTALL | re.IGNORECASE

JSON_OBJECT_PATTERNS: tuple[JsonPattern, ...] = (
    (
        re.compile(r"```(?:json)?\s*(\{.*\})\s*```", _JSON_PATTERN_FLAGS),
        1,
    ),
    (re.compile(r"\{.*\}", _JSON_PATTERN_FLAGS), 0),
)

JSON_ARRAY_PATTERNS: tuple[JsonPattern, ...] = (
    (
        re.compile(r"```(?:json)?\s*(\[.*\])\s*```", _JSON_PATTERN_FLAGS),
        1,
    ),
    (re.compile(r"\[.*\]", _JSON_PATTERN_FLAGS), 0),
)


def _extract_json_candidate(text: str, patterns: tuple[JsonPattern, ...]) -> str | None:
    """Extract first matching JSON candidate string from *text*."""
    for pattern, group_index in patterns:
        match = pattern.search(text)
        if match:
            return match.group(group_index)
    return None


def _extract_parsed_json(text: str, patterns: tuple[JsonPattern, ...]) -> Any | None:
    """Extract and parse JSON from *text* using *patterns*."""
    candidate = _extract_json_candidate(text, patterns)
    if candidate is None:
        return None
    return safe_json_loads(candidate)


class ResponseParseError(Exception):
    """Raised when LLM response cannot be parsed."""

    pass


class ResponseParser:
    """
    Parses LLM responses containing JSON data.

    Handles:
    - Markdown code fence removal (```json ... ```)
    - JSON extraction from mixed text responses
    - Parse error recovery with detailed logging
    """

    @staticmethod
    def clean_markdown_fences(response: str) -> str:
        """
        Remove markdown code fences from response.

        @param response: Raw LLM response
        @type response: str
        @return: Response with code fences removed
        @rtype: str
        """
        cleaned = response.strip()

        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            if len(lines) > CODE_BLOCK_MIN_LINES:
                # Remove first line (```json) and last line (```)
                cleaned = "\n".join(lines[1:-1])

        return cleaned

    @staticmethod
    def extract_json_object(text: str) -> dict[str, Any] | None:
        """
        Extract first JSON object from text.

        @param text: Text potentially containing JSON object
        @type text: str
        @return: Parsed JSON object or None if not found
        @rtype: dict[str, Any] | None
        """
        result = _extract_parsed_json(text, JSON_OBJECT_PATTERNS)
        return result if isinstance(result, dict) else None

    @staticmethod
    def extract_json_array(text: str) -> list[dict[str, Any]] | None:
        """
        Extract first JSON array from text.

        @param text: Text potentially containing JSON array
        @type text: str
        @return: Parsed JSON array or None if not found
        @rtype: list[dict[str, Any]] | None
        """
        result = _extract_parsed_json(text, JSON_ARRAY_PATTERNS)
        if isinstance(result, list):
            return cast(list[dict[str, Any]], result)
        return None

    def parse_organizer_agent_response(self, response: str) -> dict[str, Any]:
        """
        Parse organizer agent analysis response containing JSON.

        Handles both ```json ... ``` code blocks and plain JSON objects.
        Uses regex to extract JSON from code blocks or directly from response.

        @param response: Raw LLM organizer agent analysis response
        @type response: str
        @return: Parsed organizer agent analysis result
        @rtype: dict[str, Any]
        @raises ResponseParseError: If response cannot be parsed as JSON
        """
        json_str = _extract_json_candidate(response, JSON_OBJECT_PATTERNS)
        if json_str is None:
            logger.warning("No JSON found in organizer agent response")
            increment_metric("invalid_json")
            raise ResponseParseError("No JSON found in organizer agent response")

        result = safe_json_loads(json_str)
        if result is None:
            logger.error("Failed to parse organizer agent JSON")
            logger.debug(f"Response: {response[:500]}")
            increment_metric("invalid_json")
            raise ResponseParseError("Invalid JSON in organizer agent response")
        normalized = normalize_organizer_agent_response(result)
        log_organizer_agent_anomalies(normalized)
        return normalized
