"""
JSON Utilities - Common JSON Serialization Functions

Purpose:
    Provides reusable JSON serialization utilities for enrichment data processing.

Design Principles:
    - DRY: Consolidates repeated serialization patterns
    - SRP: Pure utility functions with no side effects
"""

import json
from typing import Any


def serialize_for_prompt(data: Any, indent: int = 2) -> str:
    """
    Serialize data for inclusion in LLM prompts.

    No truncation applied - modern LLM models (Gemini, GPT-4) have large context
    windows (1M+ tokens). Full data is needed for accurate processing.

    @param data: Data to serialize (dict, list, or any JSON-serializable value)
    @type data: Any
    @param indent: JSON indentation level (default 2)
    @type indent: int
    @return: JSON string representation, or "No data found" if data is empty/None
    @rtype: str
    """
    if not data:
        return "No data found"
    return json.dumps(data, indent=indent)


def truncate_text(text: str | None, max_chars: int) -> str:
    """
    Truncate text to maximum character length.

    @param text: Text to truncate
    @type text: str | None
    @param max_chars: Maximum number of characters
    @type max_chars: int
    @return: Truncated text or empty string if None
    @rtype: str
    """
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    return text[:max_chars]


def safe_json_loads(text: str) -> dict | list | None:
    """
    Safely parse JSON text, returning None on failure.

    Use this for optional JSON parsing where failure is acceptable
    (e.g., extracting JSON from mixed text content).

    @param text: JSON string to parse
    @type text: str
    @return: Parsed JSON (dict or list), or None if parsing fails
    @rtype: dict | list | None
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# Default truncation limits for enrichment prompts
MAX_POSTER_TEXT_CHARS = 10_000
MAX_CONTEXT_DOCUMENT_CHARS = 50_000
MAX_PROMPT_CHARS = 500_000  # ~125K tokens, well under 1M token limit
