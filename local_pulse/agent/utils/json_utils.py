"""
JSON parsing utilities for robust extraction and parsing.

This module provides utilities for extracting and parsing JSON from strings
that may contain additional text, handling various edge cases that can occur
when working with LLM outputs.
"""

import json
import re
import logging
from typing import Any, Dict, Optional, Union, List

logger = logging.getLogger(__name__)


def extract_json_from_string(text: str) -> Optional[Dict[str, Any]]:
    """
    Extract and parse a JSON object from a string that may contain extra text.
    
    This function handles various scenarios:
    - Clean JSON strings
    - JSON with leading/trailing text
    - JSON with markdown code blocks
    - Nested JSON objects
    - Multiple JSON objects (returns the first valid one)
    
    Args:
        text: String potentially containing JSON
        
    Returns:
        Parsed JSON as a dictionary, or None if no valid JSON found
    """
    if not text or not isinstance(text, str):
        return None
    
    # Try direct parsing first (fastest path)
    try:
        result = json.loads(text.strip())
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass
    
    # Remove markdown code blocks if present
    text = remove_markdown_blocks(text)
    
    # Try multiple extraction strategies
    strategies = [
        extract_by_braces,
        extract_by_regex,
        extract_from_lines,
        extract_with_repair
    ]
    
    for strategy in strategies:
        try:
            result = strategy(text)
            if result is not None:
                logger.debug(f"JSON extracted using {strategy.__name__}")
                return result
        except Exception as e:
            logger.debug(f"Strategy {strategy.__name__} failed: {e}")
            continue
    
    logger.warning(f"Failed to extract JSON from text: {text[:200]}...")
    return None


def safe_json_parse(text: str, default: Any = None) -> Any:
    """
    Safely parse JSON with a default fallback value.
    
    Args:
        text: String to parse as JSON
        default: Default value to return if parsing fails
        
    Returns:
        Parsed JSON or default value
    """
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError, AttributeError):
        return default


def remove_markdown_blocks(text: str) -> str:
    """
    Remove markdown code blocks from text.
    
    Args:
        text: Text potentially containing markdown
        
    Returns:
        Text with markdown blocks removed
    """
    # Remove ```json ... ``` blocks
    pattern = r'```(?:json)?\s*(.*?)\s*```'
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1)
    return text


def extract_by_braces(text: str) -> Optional[Dict[str, Any]]:
    """
    Extract JSON by finding balanced braces.
    
    Args:
        text: String containing JSON
        
    Returns:
        Parsed JSON dictionary or None
    """
    # Find the first opening brace
    start = text.find('{')
    if start == -1:
        return None
    
    # Count braces to find the matching closing brace
    brace_count = 0
    in_string = False
    escape_next = False
    
    for i in range(start, len(text)):
        char = text[i]
        
        if escape_next:
            escape_next = False
            continue
        
        if char == '\\':
            escape_next = True
            continue
        
        if char == '"' and not escape_next:
            in_string = not in_string
            continue
        
        if not in_string:
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0:
                    # Found matching closing brace
                    json_str = text[start:i+1]
                    try:
                        result = json.loads(json_str)
                        if isinstance(result, dict):
                            return result
                    except json.JSONDecodeError:
                        pass
                    break
    
    return None


def extract_by_regex(text: str) -> Optional[Dict[str, Any]]:
    """
    Extract JSON using regex patterns.
    
    Args:
        text: String containing JSON
        
    Returns:
        Parsed JSON dictionary or None
    """
    # Pattern for JSON objects
    patterns = [
        r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}',  # Nested objects
        r'\{[^}]+\}',  # Simple objects
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, text, re.DOTALL)
        for match in matches:
            try:
                result = json.loads(match)
                if isinstance(result, dict):
                    return result
            except json.JSONDecodeError:
                continue
    
    return None


def extract_from_lines(text: str) -> Optional[Dict[str, Any]]:
    """
    Extract JSON by looking for JSON-like lines.
    
    Args:
        text: String containing JSON
        
    Returns:
        Parsed JSON dictionary or None
    """
    lines = text.split('\n')
    json_lines = []
    in_json = False
    
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('{'):
            in_json = True
            json_lines = [line]
        elif in_json:
            json_lines.append(line)
            if stripped.endswith('}'):
                # Try to parse accumulated lines
                json_str = '\n'.join(json_lines)
                try:
                    result = json.loads(json_str)
                    if isinstance(result, dict):
                        return result
                except json.JSONDecodeError:
                    pass
                in_json = False
                json_lines = []
    
    return None


def extract_with_repair(text: str) -> Optional[Dict[str, Any]]:
    """
    Extract JSON with basic repair attempts.
    
    Args:
        text: String containing potentially malformed JSON
        
    Returns:
        Parsed JSON dictionary or None
    """
    # Find potential JSON content
    start = text.find('{')
    end = text.rfind('}')
    
    if start == -1 or end == -1 or start >= end:
        return None
    
    json_str = text[start:end+1]
    
    # Basic repairs
    repairs = [
        (r',\s*}', '}'),  # Remove trailing commas
        (r',\s*]', ']'),  # Remove trailing commas in arrays
        (r':\s*,', ': null,'),  # Replace empty values with null
        (r':\s*}', ': null}'),  # Replace empty values with null
        (r':\s*]', ': null]'),  # Replace empty values with null
        (r"'", '"'),  # Replace single quotes with double quotes
        (r'(\w+):', r'"\1":'),  # Quote unquoted keys
    ]
    
    for pattern, replacement in repairs:
        json_str = re.sub(pattern, replacement, json_str)
    
    try:
        result = json.loads(json_str)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass
    
    return None


def merge_json_objects(objects: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Merge multiple JSON objects into one.
    
    Args:
        objects: List of dictionaries to merge
        
    Returns:
        Merged dictionary
    """
    result = {}
    for obj in objects:
        if isinstance(obj, dict):
            result.update(obj)
    return result
