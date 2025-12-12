"""
Text Utilities - Smart Truncation and Text Processing

Purpose:
    Provides intelligent text truncation utilities that preserve context
    and provide visibility into what data is being removed.

Key Features:
    - Smart truncation that preserves beginning and end of text
    - Clear indication of what was truncated
    - Structure-aware truncation for JSON data
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


def smart_truncate(
    text: str, 
    max_chars: int, 
    preserve_end_chars: int = 500
) -> str:
    """
    Truncate text while preserving beginning and end.
    
    Shows what was removed, not just that truncation happened.
    This provides visibility into data loss for debugging and monitoring.
    
    @param text: Text to truncate
    @type text: str
    @param max_chars: Maximum characters to keep
    @type max_chars: int
    @param preserve_end_chars: Number of characters to preserve from the end
    @type preserve_end_chars: int
    @return: Truncated text with marker indicating what was removed
    @rtype: str
    """
    if len(text) <= max_chars:
        return text
    
    # Calculate how much to keep from start
    # Reserve space for marker text (~50 chars) and end preservation
    keep_start = max_chars - preserve_end_chars - 50  # 50 for marker
    keep_end = preserve_end_chars
    removed_chars = len(text) - keep_start - keep_end
    
    logger.info(
        f"Smart truncating text: {len(text):,} chars -> {max_chars:,} chars "
        f"(removed {removed_chars:,} chars from middle)"
    )
    
    return (
        text[:keep_start] +
        f"\n\n... [{removed_chars:,} characters truncated] ...\n\n" +
        text[-keep_end:]
    )


def smart_truncate_json(
    data: Any,
    max_chars: int = 50_000
) -> str:
    """
    Truncate JSON data intelligently, preserving structure.
    
    Attempts to truncate at object boundaries when possible,
    rather than cutting mid-structure which would break JSON parsing.
    
    @param data: Data to serialize and truncate
    @type data: Any
    @param max_chars: Maximum characters in output
    @type max_chars: int
    @return: JSON string, truncated if necessary
    @rtype: str
    """
    import json
    
    if not data:
        return "No data found"
    
    json_str = json.dumps(data, indent=2)
    
    if len(json_str) <= max_chars:
        return json_str
    
    # Try to truncate at a reasonable boundary
    # Look for the end of a complete object/array near the limit
    truncated = json_str[:max_chars]
    
    # Try to find a closing brace/bracket near the end
    last_brace = truncated.rfind('}')
    last_bracket = truncated.rfind(']')
    last_newline = truncated.rfind('\n')
    
    # Use the latest reasonable boundary
    cutoff = max(last_brace, last_bracket, last_newline)
    
    if cutoff > max_chars * 0.8:  # Only use if we're keeping >80% of target
        truncated = truncated[:cutoff]
    
    removed_chars = len(json_str) - len(truncated)
    logger.warning(
        f"Truncating large JSON data: {len(json_str):,} chars -> {len(truncated):,} chars "
        f"(removed {removed_chars:,} chars)"
    )
    
    return truncated + "\n... (truncated)"
