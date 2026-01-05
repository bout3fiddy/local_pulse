"""
Response Parser - LLM Response Parsing Utilities

Purpose:
    Parses LLM responses containing JSON data, handling common patterns like
    markdown code fences, JSON extraction, and error recovery.

Design Principles:
    - DRY: Consolidates duplicate parsing logic from EnrichmentConsolidator
    - SRP: Single responsibility - parse LLM responses to structured data
    - Reusable: Can be used by any LLM-based processor
"""

import logging
import re
from typing import Any

from apps.enrichment.utils.json_utils import safe_json_loads
from apps.enrichment.utils.llm_schema import (
    log_vision_anomalies,
    normalize_batch_consolidation_response,
    normalize_consolidation_response,
    normalize_vision_response,
)
from apps.enrichment.utils.metrics import increment_metric
from apps.shared.constants import CODE_BLOCK_MIN_LINES

logger = logging.getLogger(__name__)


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
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            return safe_json_loads(json_match.group())
        return None

    @staticmethod
    def extract_json_array(text: str) -> list[dict[str, Any]] | None:
        """
        Extract first JSON array from text.

        @param text: Text potentially containing JSON array
        @type text: str
        @return: Parsed JSON array or None if not found
        @rtype: list[dict[str, Any]] | None
        """
        json_match = re.search(r"\[.*\]", text, re.DOTALL)
        if json_match:
            return safe_json_loads(json_match.group())
        return None

    def parse_consolidation_response(
        self,
        response: str,
        entity_name: str,
    ) -> dict[str, Any]:
        """
        Parse single entity consolidation response.

        @param response: Raw LLM response
        @type response: str
        @param entity_name: Entity name for logging
        @type entity_name: str
        @return: Parsed consolidation result
        @rtype: dict[str, Any]
        @raises ResponseParseError: If response cannot be parsed
        """
        cleaned = self.clean_markdown_fences(response)
        result = self.extract_json_object(cleaned)

        if result is None:
            logger.warning(f"No JSON found in consolidation response for {entity_name}")
            increment_metric("invalid_json")
            raise ResponseParseError(f"No JSON found in response for {entity_name}")

        return normalize_consolidation_response(result)

    def parse_batch_consolidation_response(
        self,
        response: str,
        original_entities: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Parse batch consolidation response and merge with original entities.

        @param response: Raw LLM response
        @type response: str
        @param original_entities: Original entities list for merging
        @type original_entities: list[dict[str, Any]]
        @return: List of consolidated entities merged with originals
        @rtype: list[dict[str, Any]]
        @raises ResponseParseError: If response cannot be parsed
        """
        cleaned = self.clean_markdown_fences(response)
        consolidated_list = self.extract_json_array(cleaned)

        if consolidated_list is None:
            logger.warning("No JSON array found in batch consolidation response")
            increment_metric("invalid_json")
            raise ResponseParseError("No JSON array found in batch response")

        return normalize_batch_consolidation_response(consolidated_list, original_entities)

    def parse_vision_response(self, response: str) -> dict[str, Any]:
        """
        Parse vision analysis response containing JSON.

        Handles both ```json ... ``` code blocks and plain JSON objects.
        Uses regex to extract JSON from code blocks or directly from response.

        @param response: Raw LLM vision analysis response
        @type response: str
        @return: Parsed vision analysis result
        @rtype: dict[str, Any]
        @raises ResponseParseError: If response cannot be parsed as JSON
        """
        # Try to extract JSON from code block first (```json ... ```)
        json_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", response, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
        else:
            # Fallback: try to find raw JSON object
            json_match = re.search(r"\{.*\}", response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
            else:
                logger.warning("No JSON found in vision response")
                increment_metric("invalid_json")
                raise ResponseParseError("No JSON found in vision response")

        result = safe_json_loads(json_str)
        if result is None:
            logger.error("Failed to parse vision JSON")
            logger.debug(f"Response: {response[:500]}")
            increment_metric("invalid_json")
            raise ResponseParseError("Invalid JSON in vision response")
        normalized = normalize_vision_response(result)
        log_vision_anomalies(normalized)
        return normalized
