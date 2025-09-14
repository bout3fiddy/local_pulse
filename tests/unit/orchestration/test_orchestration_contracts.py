"""
Tests for Orchestration Contracts Compliance

Purpose:
    Verify that CoreAgent and ToolExecutor properly implement their contracts.
    Ensures architectural consistency with the established contract pattern.

Test Coverage:
    - DecisionAgent contract compliance
    - ExecutionEngine contract compliance
    - Result format validation
    - Metadata structure verification
"""

import pytest
from unittest.mock import Mock, AsyncMock

from de_onderbuik_v4.core.contracts.orchestration import (
    DecisionAgent, ExecutionEngine, DecisionResult, ExecutionResult,
    AgentMetadata, AgentType, ExecutionStrategy,
    validate_decision_agent, validate_execution_engine, create_agent_metadata
)
from de_onderbuik_v4.core.orchestration.nodes import CoreAgent, ToolExecutor
from de_onderbuik_v4.core.orchestration.tools import ToolRegistry


class TestOrchestrationContracts:
    """Test orchestration contract structures."""
    
    def test_agent_metadata_creation(self):
        """Test AgentMetadata creation."""
        metadata = AgentMetadata(
            agent_type=AgentType.DECISION,
            avg_latency_ms=50,
            requires_memory=True
        )
        
        assert metadata.agent_type == AgentType.DECISION
        assert metadata.avg_latency_ms == 50
        assert metadata.requires_memory is True
        assert metadata.confidence_threshold == 0.6  # Default
    
    def test_create_agent_metadata_helper(self):
        """Test create_agent_metadata helper function."""
        metadata = create_agent_metadata(
            agent_type=AgentType.EXECUTION,
            avg_latency_ms=100,
            supports_parallel=True
        )
        
        assert metadata.agent_type == AgentType.EXECUTION
        assert metadata.avg_latency_ms == 100
        assert metadata.supports_parallel is True
    
    def test_decision_result_structure(self):
        """Test DecisionResult structure."""
        result = DecisionResult(
            next_node="execute_tool",
            state_updates={"selected_tool": "discovery"},
            confidence=0.8,
            reasoning="High confidence discovery"
        )
        
        assert result.next_node == "execute_tool"
        assert result.state_updates["selected_tool"] == "discovery"
        assert result.confidence == 0.8
        assert result.reasoning == "High confidence discovery"
        
        # Test tuple conversion
        next_node, updates = result.to_tuple()
        assert next_node == "execute_tool"
        assert updates["selected_tool"] == "discovery"
    
    def test_execution_result_structure(self):
        """Test ExecutionResult structure."""
        from de_onderbuik_v4.core.contracts.tools import ToolResult
        
        tool_result = ToolResult(success=True, data={"events": [{"title": "Concert"}]})
        
        result = ExecutionResult(
            success=True,
            results=[tool_result],
            processing_time_ms=150,
            parallel_count=1
        )
        
        assert result.success is True
        assert len(result.results) == 1
        assert result.processing_time_ms == 150
        assert result.parallel_count == 1
        
        # Test dict conversion
        result_dict = result.to_dict()
        assert result_dict["success"] is True
        assert "tool_results" in result_dict
        assert result_dict["metadata"]["parallel_count"] == 1


class TestCoreAgentContractCompliance:
    """Test CoreAgent contract compliance."""
    
    @pytest.fixture
    def mock_classifier(self):
        """Mock pattern classifier."""
        classifier = Mock()
        classifier.classify.return_value = Mock(
            intent=Mock(value="discovery"),
            confidence=0.8
        )
        return classifier
    
    @pytest.fixture
    def core_agent(self, mock_classifier):
        """Create CoreAgent with mocked dependencies."""
        return CoreAgent(pattern_classifier=mock_classifier)
    
    def test_core_agent_implements_decision_agent(self, core_agent):
        """Test CoreAgent implements DecisionAgent contract."""
        assert isinstance(core_agent, DecisionAgent)
        assert hasattr(core_agent, 'metadata')
        assert isinstance(core_agent.metadata, AgentMetadata)
        assert core_agent.metadata.agent_type == AgentType.DECISION
    
    def test_core_agent_metadata(self, core_agent):
        """Test CoreAgent metadata structure."""
        metadata = core_agent.metadata
        
        assert metadata.agent_type == AgentType.DECISION
        assert metadata.avg_latency_ms == 50
        assert metadata.requires_memory is True
        assert metadata.confidence_threshold == 0.6
        assert "mem0" in metadata.dependencies
    
    @pytest.mark.asyncio
    async def test_core_agent_decide_returns_decision_result(self, core_agent):
        """Test CoreAgent.decide returns DecisionResult."""
        state = {
            "query": "Hello",
            "user_id": "test_user"
        }
        
        result = await core_agent.decide(state)
        
        assert isinstance(result, DecisionResult)
        assert result.next_node in ["execute_tool", "clarify", "respond_direct", "handle_error"]
        assert isinstance(result.state_updates, dict)
        assert isinstance(result.confidence, float)
        assert isinstance(result.reasoning, str)
    
    def test_core_agent_get_confidence_threshold(self, core_agent):
        """Test CoreAgent confidence threshold method."""
        threshold = core_agent.get_confidence_threshold()
        assert threshold == 0.6
    
    def test_core_agent_is_healthy(self, core_agent):
        """Test CoreAgent health check."""
        # Should be healthy with classifier
        assert core_agent.is_healthy() is True
        
        # Should be unhealthy without classifier
        core_agent.classifier = None
        assert core_agent.is_healthy() is False


class TestToolExecutorContractCompliance:
    """Test ToolExecutor contract compliance."""
    
    @pytest.fixture
    def tool_registry(self):
        """Mock tool registry."""
        return ToolRegistry()
    
    @pytest.fixture
    def tool_executor(self, tool_registry):
        """Create ToolExecutor with mocked dependencies."""
        return ToolExecutor(tool_registry)
    
    def test_tool_executor_implements_execution_engine(self, tool_executor):
        """Test ToolExecutor implements ExecutionEngine contract."""
        assert isinstance(tool_executor, ExecutionEngine)
        assert hasattr(tool_executor, 'metadata')
        assert isinstance(tool_executor.metadata, AgentMetadata)
        assert tool_executor.metadata.agent_type == AgentType.EXECUTION
    
    def test_tool_executor_metadata(self, tool_executor):
        """Test ToolExecutor metadata structure."""
        metadata = tool_executor.metadata
        
        assert metadata.agent_type == AgentType.EXECUTION
        assert metadata.avg_latency_ms == 200
        assert metadata.supports_parallel is True
        assert metadata.requires_memory is False
        assert "tool_registry" in metadata.dependencies
    
    @pytest.mark.asyncio
    async def test_tool_executor_execute_returns_execution_result(self, tool_executor):
        """Test ToolExecutor.execute returns ExecutionResult."""
        state = {
            "selected_tool": "nonexistent_tool",
            "tool_params": {}
        }
        
        result = await tool_executor.execute(state)
        
        assert isinstance(result, ExecutionResult)
        assert isinstance(result.success, bool)
        assert isinstance(result.results, list)
        assert isinstance(result.errors, list)
        assert isinstance(result.processing_time_ms, int)
    
    @pytest.mark.asyncio
    async def test_tool_executor_execute_parallel_returns_execution_result(self, tool_executor):
        """Test ToolExecutor.execute_parallel returns ExecutionResult."""
        state = {"user_preferences": {}}
        entities = []
        
        result = await tool_executor.execute_parallel(state, entities)
        
        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.parallel_count == 0
        assert "reason" in result.metadata
    
    def test_tool_executor_get_execution_strategy(self, tool_executor):
        """Test ToolExecutor execution strategy method."""
        strategy = tool_executor.get_execution_strategy()
        assert strategy == ExecutionStrategy.ADAPTIVE
    
    def test_tool_executor_is_healthy(self, tool_executor):
        """Test ToolExecutor health check."""
        # Should be unhealthy with empty registry
        assert tool_executor.is_healthy() is False
        
        # Add a tool to make it healthy
        mock_tool = Mock()
        mock_tool.name = "test_tool"
        mock_tool.metadata = Mock()
        mock_tool.run = AsyncMock()
        mock_tool.is_healthy = Mock(return_value=True)
        mock_tool.get_schema = Mock(return_value={})
        
        tool_executor.registry.register(mock_tool)
        assert tool_executor.is_healthy() is True


class TestContractValidationFunctions:
    """Test contract validation helper functions."""
    
    def test_validate_decision_agent(self):
        """Test validate_decision_agent function."""
        mock_classifier = Mock()
        mock_classifier.classify.return_value = Mock(intent='test', confidence=0.8)
        
        agent = CoreAgent(mock_classifier)
        assert validate_decision_agent(agent) is True
        
        # Test with non-agent
        assert validate_decision_agent("not an agent") is False
    
    def test_validate_execution_engine(self):
        """Test validate_execution_engine function."""
        registry = ToolRegistry()
        executor = ToolExecutor(registry)
        
        assert validate_execution_engine(executor) is True
        
        # Test with non-executor
        assert validate_execution_engine("not an executor") is False


@pytest.mark.parametrize("agent_type,expected_name", [
    (AgentType.DECISION, "decision"),
    (AgentType.EXECUTION, "execution"),
    (AgentType.RESPONSE, "response"),
    (AgentType.MEMORY, "memory"),
])
def test_agent_type_enum(agent_type, expected_name):
    """Test AgentType enum values."""
    assert agent_type.value == expected_name


@pytest.mark.parametrize("strategy,expected_name", [
    (ExecutionStrategy.SEQUENTIAL, "sequential"),
    (ExecutionStrategy.PARALLEL, "parallel"),
    (ExecutionStrategy.ADAPTIVE, "adaptive"),
])
def test_execution_strategy_enum(strategy, expected_name):
    """Test ExecutionStrategy enum values."""
    assert strategy.value == expected_name
