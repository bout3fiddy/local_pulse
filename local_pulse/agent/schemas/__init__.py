"""
Local Pulse Agent Schemas

This module contains input/output schemas for the MCP server API endpoints.
These schemas define the structure of requests and responses for agent interactions.
"""

from .agent_schemas import (
    ResearchInput,
    ResearchOutput,
    EventDiscoveryInput,
    EventDiscoveryOutput,
    AgentError,
)

__all__ = [
    "ResearchInput",
    "ResearchOutput",
    "EventDiscoveryInput", 
    "EventDiscoveryOutput",
    "AgentError",
]
