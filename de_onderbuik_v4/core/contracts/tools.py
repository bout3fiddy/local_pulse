"""
Tool Contracts - LangGraph Orchestration Tool Interfaces

Purpose:
    Defines the standard interface contracts for all orchestration tools.
    Ensures consistent tool behavior and enables proper abstraction.

Critical Components:
    - ToolContract: Base protocol for all tools
    - ToolMetadata: Standard metadata structure
    - ToolResult: Standard result format
    - ToolRegistry: Registry interface contract

Navigation Guide:
    1. Start with ToolContract for the main interface
    2. See ToolMetadata for required tool information
    3. Check ToolResult for standard response format
    4. Review ToolRegistryContract for registry behavior

Design Decisions:
    - Protocol-based contracts for duck typing
    - Standard metadata structure for observability
    - Consistent result format for state management
    - Health checking interface for monitoring

Dependencies:
    - Used by: All orchestration tools and registry
    - Depends on: typing protocols
    - External: None (pure interface definitions)

Example Usage:
    class MyTool(ToolContract):
        name = "my_tool"
        description = "My custom tool"
        metadata = ToolMetadata(...)
        
        async def run(self, **kwargs) -> ToolResult:
            return ToolResult(success=True, data={"result": "value"})

Performance Notes:
    - Interface overhead: negligible
    - Type checking: compile-time only
    - Runtime: no performance impact
"""

from typing import Protocol, Dict, Any, Optional, List, runtime_checkable
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum


class ToolType(Enum):
    """Tool type classification for organization."""
    DISCOVERY = "discovery"
    ENRICHMENT = "enrichment"
    INGESTION = "ingestion"
    QUEUE = "queue"
    PROFILE = "profile"
    UTILITY = "utility"


@dataclass
class ToolMetadata:
    """Standard metadata structure for all tools."""
    cost_per_call: float = 0.0
    avg_latency_ms: int = 100
    requires_auth: bool = False
    cacheable: bool = True
    cache_ttl_seconds: int = 1800
    tool_type: ToolType = ToolType.UTILITY
    version: str = "1.0.0"
    description: str = ""
    dependencies: List[str] = field(default_factory=list)
    rate_limit_per_minute: Optional[int] = None
    max_concurrent: Optional[int] = None


@dataclass
class ToolResult:
    """Standard result format for all tools."""
    success: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    error_type: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    processing_time_ms: int = 0
    cost_usd: float = 0.0
    cached: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for state updates."""
        result = {
            "success": self.success,
            "data": self.data,
            "metadata": {
                **self.metadata,
                "processing_time_ms": self.processing_time_ms,
                "cost_usd": self.cost_usd,
                "cached": self.cached,
                "timestamp": datetime.now().isoformat()
            }
        }
        
        if self.error:
            result["error"] = self.error
            result["error_type"] = self.error_type
            
        return result


@runtime_checkable
class ToolContract(Protocol):
    """
    Base contract for all orchestration tools.
    
    All tools must implement this interface to be compatible
    with the orchestration system.
    """
    
    name: str
    description: str
    metadata: ToolMetadata
    
    async def run(self, **kwargs) -> ToolResult:
        """
        Execute the tool with given parameters.
        
        @param kwargs: Tool-specific parameters
        @return: Standardized tool result
        @rtype: ToolResult
        """
        ...
    
    def is_healthy(self) -> bool:
        """
        Check if the tool is healthy and ready to use.
        
        @return: True if tool is operational
        @rtype: bool
        """
        ...
    
    def get_schema(self) -> Dict[str, Any]:
        """
        Get the parameter schema for this tool.
        
        @return: JSON schema describing expected parameters
        @rtype: Dict[str, Any]
        """
        ...


@runtime_checkable
class ToolRegistryContract(Protocol):
    """Contract for tool registry implementations."""
    
    def register(self, tool: ToolContract) -> None:
        """
        Register a tool in the registry.
        
        @param tool: Tool to register
        @type tool: ToolContract
        """
        ...
    
    def get(self, tool_name: str) -> Optional[ToolContract]:
        """
        Get a tool by name.
        
        @param tool_name: Name of the tool
        @type tool_name: str
        @return: Tool instance or None
        @rtype: Optional[ToolContract]
        """
        ...
    
    def get_available_tools(self) -> List[str]:
        """
        Get list of all registered tool names.
        
        @return: List of tool names
        @rtype: List[str]
        """
        ...
    
    def get_tool_metadata(self, tool_name: str) -> Optional[ToolMetadata]:
        """
        Get metadata for a specific tool.
        
        @param tool_name: Name of the tool
        @type tool_name: str
        @return: Tool metadata or None
        @rtype: Optional[ToolMetadata]
        """
        ...
    
    async def check_tool_health(self, tool_name: str) -> Dict[str, Any]:
        """
        Check health of a specific tool.
        
        @param tool_name: Name of the tool
        @type tool_name: str
        @return: Health check result
        @rtype: Dict[str, Any]
        """
        ...


# Tool-specific interfaces (not extending Protocol)
class DiscoveryToolInterface:
    """Interface specification for discovery/search tools."""
    
    async def search(self, 
                    query: str,
                    filters: Optional[Dict] = None,
                    user_preferences: Optional[Dict] = None,
                    **kwargs) -> ToolResult:
        """Search for events based on criteria."""
        raise NotImplementedError


class EnrichmentToolInterface:
    """Interface specification for enrichment tools."""
    
    async def enrich(self,
                    entity_type: str,
                    entity_data: Dict,
                    budget_usd: float = 0.01,
                    **kwargs) -> ToolResult:
        """Enrich entity with external data."""
        raise NotImplementedError


class QueueToolInterface:
    """Interface specification for queue management tools."""
    
    async def submit_job(self,
                        job_type: str,
                        job_data: Dict,
                        priority: str = "NORMAL",
                        **kwargs) -> ToolResult:
        """Submit a job to the queue."""
        raise NotImplementedError
    
    async def get_job_status(self, job_id: str, **kwargs) -> ToolResult:
        """Get status of a specific job."""
        raise NotImplementedError


class OrganizerToolInterface:
    """Interface specification for organizer/ingestion tools."""
    
    async def ingest_content(self,
                           content: str,
                           content_type: str = "text",
                           organizer_id: Optional[str] = None,
                           **kwargs) -> ToolResult:
        """Ingest content for processing."""
        raise NotImplementedError
    
    async def preview_content(self,
                            content: str,
                            content_type: str = "text",
                            **kwargs) -> ToolResult:
        """Preview content extraction without ingesting."""
        raise NotImplementedError


# Helper functions for tool validation
def validate_tool_contract(tool: Any) -> bool:
    """
    Validate that a tool implements the ToolContract.
    
    @param tool: Tool instance to validate
    @type tool: Any
    @return: True if tool is contract-compliant
    @rtype: bool
    """
    return isinstance(tool, ToolContract)


def create_tool_metadata(
    tool_type: ToolType,
    cost_per_call: float = 0.0,
    avg_latency_ms: int = 100,
    requires_auth: bool = False,
    **kwargs
) -> ToolMetadata:
    """
    Create standardized tool metadata.
    
    @param tool_type: Type of tool
    @type tool_type: ToolType
    @param cost_per_call: Cost per tool execution
    @type cost_per_call: float
    @param avg_latency_ms: Average execution time
    @type avg_latency_ms: int
    @param requires_auth: Whether tool requires authentication
    @type requires_auth: bool
    @return: Tool metadata instance
    @rtype: ToolMetadata
    """
    return ToolMetadata(
        tool_type=tool_type,
        cost_per_call=cost_per_call,
        avg_latency_ms=avg_latency_ms,
        requires_auth=requires_auth,
        **kwargs
    )
