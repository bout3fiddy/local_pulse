"""
Tool Registry - Centralized Tool Management

Purpose:
    Provides centralized registration and access to all tools used by the orchestrator.
    Handles tool discovery, initialization, and lifecycle management.

Critical Components:
    - ToolRegistry: Main registry class
    - Tool metadata: Standard tool interface
    - Factory methods: Tool creation and initialization
    - Health checking: Tool availability monitoring

Navigation Guide:
    1. Start with register() to add tools
    2. Use get() to retrieve tools by name
    3. Check get_available_tools() for discovery
    4. Review health checking in check_tool_health()

Design Decisions:
    - Lazy initialization for tools
    - Standard tool interface with metadata
    - Health monitoring for external dependencies
    - Factory pattern for tool creation

Dependencies:
    - Used by: ToolExecutor, ConversationOrchestrator
    - Depends on: Individual tool implementations
    - External: None (tools handle their own externals)

Example Usage:
    registry = ToolRegistry()
    registry.register(DiscoveryTool(...))
    tool = registry.get("discovery_tool")
    result = await tool.run(**params)

Performance Notes:
    - Tool registration: <1ms per tool
    - Tool retrieval: <1ms (dict lookup)
    - Health checks: varies by tool
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import logging

from ...contracts.tools import ToolContract, ToolRegistryContract, ToolMetadata, ToolResult
from ...observability.structured_logger import get_logger


class ToolRegistry(ToolRegistryContract):
    """Centralized registry for all orchestration tools."""
    
    def __init__(self):
        """Initialize empty tool registry."""
        self._tools: Dict[str, ToolContract] = {}
        self._metadata: Dict[str, ToolMetadata] = {}
        self.logger = get_logger(__name__)
        
    def register(self, tool: ToolContract) -> None:
        """
        Register a tool in the registry.
        
        @param tool: Tool instance to register
        @type tool: ToolContract
        """
        if not hasattr(tool, 'name') or not tool.name:
            raise ValueError("Tool must have a non-empty 'name' attribute")
            
        if not hasattr(tool, 'run'):
            raise ValueError("Tool must have a 'run' method")
            
        self._tools[tool.name] = tool
        
        # Store metadata properly
        tool_metadata = getattr(tool, 'metadata', None)
        if isinstance(tool_metadata, ToolMetadata):
            self._metadata[tool.name] = tool_metadata
        else:
            # Convert dict to ToolMetadata for consistency
            metadata_dict = tool_metadata if isinstance(tool_metadata, dict) else {}
            self._metadata[tool.name] = ToolMetadata(**metadata_dict)
        
        self.logger.info(
            f"Registered tool: {tool.name}",
            extra={
                "tool": tool.name,
                "description": getattr(tool, 'description', ''),
                "tool_type": self._metadata[tool.name].tool_type.value,
                "cost_per_call": self._metadata[tool.name].cost_per_call
            }
        )
    
    def get(self, tool_name: str) -> Optional[ToolContract]:
        """
        Get a tool by name.
        
        @param tool_name: Name of the tool to retrieve
        @type tool_name: str
        @return: Tool instance or None if not found
        @rtype: Optional[ToolContract]
        """
        return self._tools.get(tool_name)
    
    def get_available_tools(self) -> List[str]:
        """
        Get list of all registered tool names.
        
        @return: List of tool names
        @rtype: List[str]
        """
        return list(self._tools.keys())
    
    def get_tool_metadata(self, tool_name: str) -> Optional[ToolMetadata]:
        """
        Get metadata for a specific tool.
        
        @param tool_name: Name of the tool
        @type tool_name: str
        @return: Tool metadata or None if not found
        @rtype: Optional[ToolMetadata]
        """
        return self._metadata.get(tool_name)
    
    def get_all_metadata(self) -> Dict[str, ToolMetadata]:
        """
        Get metadata for all registered tools.
        
        @return: Dictionary mapping tool names to metadata
        @rtype: Dict[str, ToolMetadata]
        """
        return self._metadata.copy()
    
    async def check_tool_health(self, tool_name: str) -> Dict[str, Any]:
        """
        Check health of a specific tool.
        
        @param tool_name: Name of the tool to check
        @type tool_name: str
        @return: Health check result
        @rtype: Dict[str, Any]
        """
        tool = self._tools.get(tool_name)
        if not tool:
            return {
                "tool": tool_name,
                "healthy": False,
                "error": "Tool not found",
                "timestamp": datetime.now().isoformat()
            }
        
        try:
            # Check if tool has health check method
            if hasattr(tool, 'is_healthy'):
                healthy = tool.is_healthy()
            else:
                # Assume healthy if no health check method
                healthy = True
                
            return {
                "tool": tool_name,
                "healthy": healthy,
                "timestamp": datetime.now().isoformat(),
                "metadata": self._metadata.get(tool_name, {})
            }
            
        except Exception as e:
            self.logger.error(
                f"Health check failed for tool {tool_name}",
                extra={"tool": tool_name, "error": str(e)},
                exc_info=True
            )
            
            return {
                "tool": tool_name,
                "healthy": False,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    async def check_all_health(self) -> Dict[str, Dict[str, Any]]:
        """
        Check health of all registered tools.
        
        @return: Dictionary mapping tool names to health results
        @rtype: Dict[str, Dict[str, Any]]
        """
        results = {}
        for tool_name in self._tools.keys():
            results[tool_name] = await self.check_tool_health(tool_name)
        return results
    
    def unregister(self, tool_name: str) -> bool:
        """
        Unregister a tool from the registry.
        
        @param tool_name: Name of the tool to unregister
        @type tool_name: str
        @return: True if tool was found and removed, False otherwise
        @rtype: bool
        """
        if tool_name in self._tools:
            del self._tools[tool_name]
            del self._metadata[tool_name]
            
            self.logger.info(f"Unregistered tool: {tool_name}")
            return True
        return False
    
    def clear(self) -> None:
        """Clear all registered tools."""
        self._tools.clear()
        self._metadata.clear()
        self.logger.info("Cleared all registered tools")
    
    def __len__(self) -> int:
        """Get number of registered tools."""
        return len(self._tools)
    
    def __contains__(self, tool_name: str) -> bool:
        """Check if a tool is registered."""
        return tool_name in self._tools
