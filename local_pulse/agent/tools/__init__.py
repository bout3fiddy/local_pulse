"""
Local Pulse Agent Tools

This module contains all the tools (capabilities) that the agent can use.
Each tool is a well-defined Python function with a clear docstring that the LLM uses
to understand its purpose and when to use it.
"""

from .event_tools import (
    search_events_tool,
    analyze_poster_tool,
    enrich_event_tool,
    parse_query_tool,
)
from .web_tools import web_search_tool

__all__ = [
    "search_events_tool",
    "analyze_poster_tool",
    "enrich_event_tool",
    "parse_query_tool",
    "web_search_tool",
]
