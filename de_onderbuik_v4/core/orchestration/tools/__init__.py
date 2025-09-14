"""
LangGraph Tool Wrappers

Purpose:
    Provides LangGraph-compatible tool wrappers for all existing services.
    Each tool follows the standard interface with run() method and metadata.

Available Tools:
    - DiscoveryTool: Event search and ranking
    - EnrichmentTool: Entity enrichment with Tavily
    - QueueTool: Async job management
    - OrganizerTool: Event ingestion
    - ToolRegistry: Tool registration and management

Components:
    - tool_registry: Centralized tool management
    - discovery_tool: Event search wrapper
    - enrichment_tool: Entity enrichment wrapper
    - queue_tool: Job management wrapper
    - organizer_tool: Content ingestion wrapper

Example Usage:
    from .tool_registry import ToolRegistry
    from .discovery_tool import DiscoveryTool
    
    registry = ToolRegistry()
    registry.register(DiscoveryTool(...))
    tool = registry.get("discovery_tool")
"""

from .tool_registry import ToolRegistry
from ...contracts.tools import ToolContract, ToolMetadata, ToolResult, ToolType
from .discovery_tool import DiscoveryTool
from .enrichment_tool import EnrichmentTool
from .queue_tool import QueueTool
from .organizer_tool import OrganizerTool

__all__ = [
    "ToolRegistry",
    "ToolContract",
    "ToolMetadata", 
    "ToolResult",
    "ToolType",
    "DiscoveryTool",
    "EnrichmentTool", 
    "QueueTool",
    "OrganizerTool"
]

# Tool registry for easy access
TOOL_CLASSES = {
    "discovery": DiscoveryTool,
    "enrichment": EnrichmentTool,
    "queue": QueueTool,
    "organizer": OrganizerTool
}


def create_tool(tool_name: str, **kwargs):
    """
    Factory function to create tools.

    @param tool_name: Name of the tool to create
    @type tool_name: str
    @param kwargs: Tool-specific initialization parameters
    @return: Initialized tool instance
    """
    if tool_name not in TOOL_CLASSES:
        raise ValueError(f"Unknown tool: {tool_name}. Available: {list(TOOL_CLASSES.keys())}")

    tool_class = TOOL_CLASSES[tool_name]
    return tool_class(**kwargs)


def create_default_registry(**service_kwargs) -> ToolRegistry:
    """
    Create a registry with all default tools.
    
    @param service_kwargs: Service instances for tool initialization
    @return: Populated tool registry
    @rtype: ToolRegistry
    """
    registry = ToolRegistry()
    
    # Create and register all tools
    for tool_name, tool_class in TOOL_CLASSES.items():
        try:
            tool = tool_class(**service_kwargs)
            registry.register(tool)
        except Exception as e:
            # Log warning but continue with other tools
            import logging
            logging.getLogger(__name__).warning(
                f"Failed to create {tool_name}: {e}"
            )
    
    return registry
