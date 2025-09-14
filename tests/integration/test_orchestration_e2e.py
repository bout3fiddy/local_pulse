"""
End-to-End Orchestration Tests

Purpose:
    Test the complete orchestration system with real components where possible.
    Validates the LangGraph orchestration with mem0 integration.

Test Coverage:
    - Basic orchestration flow without external dependencies
    - State transitions and memory handling
    - Tool registry and execution
    - Error handling and fallback behavior
"""

import pytest
import os
from unittest.mock import Mock, AsyncMock, patch

from de_onderbuik_v4.core.orchestration import ConversationOrchestrator, create_initial_state


@pytest.fixture
def mock_db_manager():
    """Mock ChromaDB manager for testing."""
    db_manager = Mock()
    db_manager.client = Mock()
    db_manager.initialize = AsyncMock()
    db_manager.get_collection.return_value = Mock()
    return db_manager


@pytest.mark.asyncio
async def test_orchestrator_basic_initialization(mock_db_manager):
    """Test basic orchestrator initialization."""
    # Test without mem0 to avoid external dependencies
    with patch.dict(os.environ, {}, clear=True):
        orchestrator = ConversationOrchestrator(
            db_manager=mock_db_manager,
            enable_persistence=False
        )
        
        # Should initialize without errors
        assert orchestrator is not None
        assert orchestrator.db_manager == mock_db_manager
        assert orchestrator.mem0 is None  # No API key provided


@pytest.mark.asyncio
async def test_orchestrator_fallback_flow(mock_db_manager):
    """Test orchestrator fallback flow when LangGraph is not available."""
    with patch.dict(os.environ, {}, clear=True):
        orchestrator = ConversationOrchestrator(
            db_manager=mock_db_manager,
            enable_persistence=False
        )
        
        # Mock core agent to return simple greeting
        orchestrator.core_agent = Mock()
        orchestrator.core_agent.decide = AsyncMock(return_value=(
            "respond_direct",
            {
                "detected_intent": "greeting",
                "confidence_score": 0.9,
                "response": "Hello! How can I help you?",
                "user_language": "en"
            }
        ))
        
        # Mock response orchestrator
        orchestrator.response_orchestrator = Mock()
        orchestrator.response_orchestrator.generate = AsyncMock(return_value={
            "text": "Hello! How can I help you?",
            "strategy": "template",
            "cost_usd": 0.0,
            "processing_time_ms": 10
        })
        
        result = await orchestrator.invoke({
            "query": "Hello",
            "user_id": "test_user"
        })
        
        assert result["response"] == "Hello! How can I help you?"
        assert result["detected_intent"] == "greeting"
        assert result["confidence_score"] == 0.9


@pytest.mark.asyncio
async def test_state_creation_and_extraction():
    """Test state creation and extraction functions."""
    # Create initial state
    initial_state = create_initial_state(
        query="Find concerts",
        user_id="user123",
        session_id="session456"
    )
    
    assert initial_state["query"] == "Find concerts"
    assert initial_state["user_id"] == "user123"
    assert initial_state["session_id"] == "session456"
    
    # Add response data
    initial_state.update({
        "response": "Here are some concerts",
        "detected_intent": "discovery",
        "confidence_score": 0.8,
        "user_language": "en"
    })
    
    # Extract output state
    from de_onderbuik_v4.core.orchestration.state import extract_output_state
    output = extract_output_state(initial_state)
    
    assert output["response"] == "Here are some concerts"
    assert output["detected_intent"] == "discovery"
    assert output["confidence_score"] == 0.8
    assert output["language_used"] == "en"


@pytest.mark.asyncio
async def test_tool_registry_basic_functionality():
    """Test basic tool registry functionality."""
    from de_onderbuik_v4.core.orchestration.tools import ToolRegistry
    
    registry = ToolRegistry()
    
    # Create a simple mock tool
    mock_tool = Mock()
    mock_tool.name = "test_tool"
    mock_tool.description = "Test tool"
    mock_tool.metadata = {"cost": 0.0}
    mock_tool.run = AsyncMock(return_value={"success": True})
    mock_tool.is_healthy = Mock(return_value=True)
    
    # Register tool
    registry.register(mock_tool)
    
    # Test retrieval
    retrieved_tool = registry.get("test_tool")
    assert retrieved_tool == mock_tool
    
    # Test metadata
    metadata = registry.get_tool_metadata("test_tool")
    assert metadata == {"cost": 0.0}
    
    # Test health check
    health = await registry.check_tool_health("test_tool")
    assert health["healthy"] is True
    assert health["tool"] == "test_tool"


@pytest.mark.asyncio
async def test_tool_execution_basic():
    """Test basic tool execution through registry."""
    from de_onderbuik_v4.core.orchestration.tools import ToolRegistry
    from de_onderbuik_v4.core.orchestration.nodes.tool_executor import ToolExecutor
    
    # Create registry with mock tool
    registry = ToolRegistry()
    
    mock_tool = Mock()
    mock_tool.name = "test_tool"
    mock_tool.run = AsyncMock(return_value={"success": True, "data": "test_result"})
    
    registry.register(mock_tool)
    
    # Create executor
    executor = ToolExecutor(registry)
    
    # Create state for execution
    state = {
        "selected_tool": "test_tool",
        "tool_params": {"param1": "value1"}
    }
    
    # Execute
    result = await executor.execute(state)
    
    # Verify
    assert "tool_results" in result
    assert result["tool_results"][0]["success"] is True
    assert result["tool_results"][0]["data"] == "test_result"
    assert "processing_time_ms" in result


def test_import_orchestration_components():
    """Test that all orchestration components can be imported."""
    # Test state imports
    from de_onderbuik_v4.core.orchestration.state import (
        AppState, InputState, OutputState, IntentType
    )
    
    # Test node imports
    from de_onderbuik_v4.core.orchestration.nodes import CoreAgent, ToolExecutor
    
    # Test tool imports
    from de_onderbuik_v4.core.orchestration.tools import (
        ToolRegistry, DiscoveryTool, EnrichmentTool, QueueTool, OrganizerTool
    )
    
    # Test main orchestrator import
    from de_onderbuik_v4.core.orchestration import ConversationOrchestrator
    
    # All imports should succeed
    assert AppState is not None
    assert ConversationOrchestrator is not None


@pytest.mark.asyncio
async def test_orchestrator_with_missing_services(mock_db_manager):
    """Test orchestrator graceful handling of missing services."""
    with patch.dict(os.environ, {}, clear=True):
        # Mock all service imports to fail
        with patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.UnifiedExtractor', 
                  side_effect=ImportError("Service not available")):
            
            orchestrator = ConversationOrchestrator(
                db_manager=mock_db_manager,
                enable_persistence=False
            )
            
            # Should still initialize
            assert orchestrator is not None
            # Services should be None due to import failure
            assert orchestrator.unified_extractor is None


def test_recipe_compliance_checklist():
    """Verify Recipe 018 implementation compliance."""
    # Check that all required components exist
    components = [
        "de_onderbuik_v4.core.orchestration.state",
        "de_onderbuik_v4.core.orchestration.nodes.core_agent",
        "de_onderbuik_v4.core.orchestration.nodes.tool_executor",
        "de_onderbuik_v4.core.orchestration.tools.discovery_tool",
        "de_onderbuik_v4.core.orchestration.tools.enrichment_tool",
        "de_onderbuik_v4.core.orchestration.tools.queue_tool",
        "de_onderbuik_v4.core.orchestration.tools.organizer_tool",
        "de_onderbuik_v4.core.orchestration.conversation_orchestrator"
    ]
    
    for component in components:
        try:
            __import__(component)
        except ImportError as e:
            pytest.fail(f"Required component {component} not importable: {e}")
    
    # Verify mem0 dependency is available
    try:
        import mem0
    except ImportError:
        pytest.fail("mem0 dependency not available")
    
    # Verify LangGraph dependency is available
    try:
        import langgraph
    except ImportError:
        pytest.fail("langgraph dependency not available")
