"""
Event-related tools for the Local Pulse agent.

This module re-exports all tools from the modular tool files to maintain
backward compatibility while using the new fully-agentic architecture.
"""

# Re-export all tools from modular files
from .conversation import (
    search_events_tool,
    generate_event_response_tool,
    is_conversational_query,
    is_conversational_query_sync,
    QueryParser
)

from .analysis import (
    analyze_poster_tool
)

from .enrichment import (
    enrich_event_data_tool
)

# Create aliases for backward compatibility
enrich_event_tool = enrich_event_data_tool  # Alias for tests
parse_query_tool = QueryParser.parse  # Alias for parsing

# Export all tools for easy import
__all__ = [
    'search_events_tool',
    'generate_event_response_tool',
    'analyze_poster_tool',
    'enrich_event_data_tool',
    'enrich_event_tool',  # Alias
    'parse_query_tool',  # Alias
    'is_conversational_query'
]