"""
Tests for Tool Contracts Compliance

Purpose:
    Verify that all tools properly implement the defined contracts.
    Ensures architectural consistency and interface compliance.

Test Coverage:
    - Tool contract interface compliance
    - ToolMetadata structure validation
    - ToolResult format verification
    - Tool registry contract compliance
"""

import pytest
from unittest.mock import Mock, AsyncMock

from de_onderbuik_v4.core.contracts.tools import (
    ToolContract, ToolMetadata, ToolResult, ToolType,
    DiscoveryToolInterface, EnrichmentToolInterface,
    QueueToolInterface, OrganizerToolInterface,
    validate_tool_contract, create_tool_metadata
)
from de_onderbuik_v4.core.orchestration.tools import (
    ToolRegistry, DiscoveryTool, EnrichmentTool, QueueTool, OrganizerTool
)


class TestToolMetadata:
    """Test ToolMetadata structure."""
    
    def test_tool_metadata_creation(self):
        """Test ToolMetadata creation with defaults."""
        metadata = ToolMetadata()
        
        assert metadata.cost_per_call == 0.0
        assert metadata.avg_latency_ms == 100
        assert metadata.requires_auth is False
        assert metadata.cacheable is True
        assert metadata.cache_ttl_seconds == 1800
        assert metadata.tool_type == ToolType.UTILITY
    
    def test_tool_metadata_custom_values(self):
        """Test ToolMetadata with custom values."""
        metadata = ToolMetadata(
            tool_type=ToolType.DISCOVERY,
            cost_per_call=0.001,
            avg_latency_ms=200,
            requires_auth=True,
            dependencies=["search_engine", "cache"]
        )
        
        assert metadata.tool_type == ToolType.DISCOVERY
        assert metadata.cost_per_call == 0.001
        assert metadata.avg_latency_ms == 200
        assert metadata.requires_auth is True
        assert metadata.dependencies == ["search_engine", "cache"]
    
    def test_create_tool_metadata_helper(self):
        """Test create_tool_metadata helper function."""
        metadata = create_tool_metadata(
            tool_type=ToolType.ENRICHMENT,
            cost_per_call=0.01,
            description="Test enrichment tool"
        )
        
        assert metadata.tool_type == ToolType.ENRICHMENT
        assert metadata.cost_per_call == 0.01
        assert metadata.description == "Test enrichment tool"


class TestToolResult:
    """Test ToolResult structure."""
    
    def test_tool_result_success(self):
        """Test successful ToolResult creation."""
        result = ToolResult(
            success=True,
            data={"events": [{"title": "Concert"}]},
            processing_time_ms=150,
            cost_usd=0.001
        )
        
        assert result.success is True
        assert result.data["events"][0]["title"] == "Concert"
        assert result.processing_time_ms == 150
        assert result.cost_usd == 0.001
        assert result.error is None
    
    def test_tool_result_failure(self):
        """Test failure ToolResult creation."""
        result = ToolResult(
            success=False,
            error="Network timeout",
            error_type="TimeoutError",
            data={}
        )
        
        assert result.success is False
        assert result.error == "Network timeout"
        assert result.error_type == "TimeoutError"
        assert result.data == {}
    
    def test_tool_result_to_dict(self):
        """Test ToolResult conversion to dictionary."""
        result = ToolResult(
            success=True,
            data={"test": "value"},
            processing_time_ms=100,
            cached=True
        )
        
        result_dict = result.to_dict()
        
        assert result_dict["success"] is True
        assert result_dict["data"] == {"test": "value"}
        assert result_dict["metadata"]["processing_time_ms"] == 100
        assert result_dict["metadata"]["cached"] is True
        assert "timestamp" in result_dict["metadata"]


class TestToolRegistry:
    """Test ToolRegistry contract compliance."""
    
    def test_tool_registry_initialization(self):
        """Test ToolRegistry initialization."""
        registry = ToolRegistry()
        
        assert len(registry) == 0
        assert registry.get_available_tools() == []
    
    def test_tool_registration(self):
        """Test tool registration."""
        registry = ToolRegistry()
        
        # Create mock tool that implements ToolContract
        mock_tool = Mock()
        mock_tool.name = "test_tool"
        mock_tool.description = "Test tool"
        mock_tool.metadata = ToolMetadata(tool_type=ToolType.UTILITY)
        mock_tool.run = AsyncMock()
        mock_tool.is_healthy = Mock(return_value=True)
        mock_tool.get_schema = Mock(return_value={})
        
        # Register tool
        registry.register(mock_tool)
        
        assert len(registry) == 1
        assert "test_tool" in registry
        assert registry.get("test_tool") == mock_tool
    
    def test_tool_registration_validation(self):
        """Test tool registration validation."""
        registry = ToolRegistry()
        
        # Test missing name
        bad_tool = Mock()
        bad_tool.name = ""
        
        with pytest.raises(ValueError, match="non-empty 'name' attribute"):
            registry.register(bad_tool)
        
        # Test missing run method
        bad_tool2 = Mock()
        bad_tool2.name = "bad_tool"
        if hasattr(bad_tool2, 'run'):
            delattr(bad_tool2, 'run')
        
        with pytest.raises(ValueError, match="'run' method"):
            registry.register(bad_tool2)
    
    @pytest.mark.asyncio
    async def test_tool_health_checking(self):
        """Test tool health checking."""
        registry = ToolRegistry()
        
        # Create healthy tool
        healthy_tool = Mock()
        healthy_tool.name = "healthy_tool"
        healthy_tool.metadata = ToolMetadata()
        healthy_tool.run = AsyncMock()
        healthy_tool.is_healthy = Mock(return_value=True)
        healthy_tool.get_schema = Mock(return_value={})
        
        registry.register(healthy_tool)
        
        # Check health
        health = await registry.check_tool_health("healthy_tool")
        
        assert health["tool"] == "healthy_tool"
        assert health["healthy"] is True
        assert "timestamp" in health
    
    def test_tool_metadata_retrieval(self):
        """Test tool metadata retrieval."""
        registry = ToolRegistry()
        
        metadata = ToolMetadata(
            tool_type=ToolType.DISCOVERY,
            cost_per_call=0.001
        )
        
        tool = Mock()
        tool.name = "meta_tool"
        tool.metadata = metadata
        tool.run = AsyncMock()
        tool.is_healthy = Mock(return_value=True)
        tool.get_schema = Mock(return_value={})
        
        registry.register(tool)
        
        retrieved_metadata = registry.get_tool_metadata("meta_tool")
        assert retrieved_metadata.tool_type == ToolType.DISCOVERY
        assert retrieved_metadata.cost_per_call == 0.001


class TestToolContractCompliance:
    """Test that actual tools implement contracts properly."""
    
    def test_discovery_tool_implements_contract(self):
        """Test DiscoveryTool implements required interface."""
        tool = DiscoveryTool()
        
        # Check required attributes
        assert hasattr(tool, 'name')
        assert hasattr(tool, 'description') 
        assert hasattr(tool, 'metadata')
        assert hasattr(tool, 'run')
        assert hasattr(tool, 'is_healthy')
        assert hasattr(tool, 'get_schema')
        
        # Check metadata is proper type
        assert isinstance(tool.metadata, ToolMetadata)
        assert tool.metadata.tool_type == ToolType.DISCOVERY
        
        # Check DiscoveryToolInterface methods
        assert hasattr(tool, 'search')
    
    def test_enrichment_tool_implements_contract(self):
        """Test EnrichmentTool implements required interface.""" 
        tool = EnrichmentTool()
        
        # Check required attributes
        assert hasattr(tool, 'name')
        assert hasattr(tool, 'description')
        assert hasattr(tool, 'metadata')
        assert hasattr(tool, 'run')
        assert hasattr(tool, 'is_healthy')
    
    def test_queue_tool_implements_contract(self):
        """Test QueueTool implements required interface."""
        tool = QueueTool()
        
        # Check required attributes
        assert hasattr(tool, 'name')
        assert hasattr(tool, 'description')
        assert hasattr(tool, 'metadata')
        assert hasattr(tool, 'run')
        assert hasattr(tool, 'is_healthy')
    
    def test_organizer_tool_implements_contract(self):
        """Test OrganizerTool implements required interface."""
        tool = OrganizerTool()
        
        # Check required attributes
        assert hasattr(tool, 'name')
        assert hasattr(tool, 'description')
        assert hasattr(tool, 'metadata')
        assert hasattr(tool, 'run')
        assert hasattr(tool, 'is_healthy')


def test_validate_tool_contract_function():
    """Test validate_tool_contract helper function."""
    # Create a mock tool that implements ToolContract
    valid_tool = Mock()
    valid_tool.name = "valid_tool"
    valid_tool.description = "Valid tool"
    valid_tool.metadata = ToolMetadata()
    valid_tool.run = AsyncMock()
    valid_tool.is_healthy = Mock(return_value=True)
    valid_tool.get_schema = Mock(return_value={})
    
    # Should validate as compliant
    assert validate_tool_contract(valid_tool) is True
    
    # Test with non-compliant object
    invalid_tool = "not a tool"
    assert validate_tool_contract(invalid_tool) is False


@pytest.mark.parametrize("tool_type,expected_name", [
    (ToolType.DISCOVERY, "discovery"),
    (ToolType.ENRICHMENT, "enrichment"),
    (ToolType.INGESTION, "ingestion"),
    (ToolType.QUEUE, "queue"),
    (ToolType.PROFILE, "profile"),
    (ToolType.UTILITY, "utility"),
])
def test_tool_type_enum(tool_type, expected_name):
    """Test ToolType enum values."""
    assert tool_type.value == expected_name
