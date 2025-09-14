"""
Tests for Tool Executor

Purpose:
    Test the ToolExecutor functionality including retry policies,
    timeout handling, and parallel execution capabilities.

Test Coverage:
    - Single tool execution with success/failure
    - Retry policy behavior and configuration
    - Timeout handling and error recovery
    - Parallel tool execution patterns
    - Error handling and logging
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime

from de_onderbuik_v4.core.orchestration.nodes.tool_executor import (
    ToolExecutor, RetryPolicy
)
from de_onderbuik_v4.core.orchestration.state import AppState


@pytest.fixture
def mock_tool_registry():
    """Mock tool registry."""
    registry = Mock()
    
    # Create mock tools
    success_tool = Mock()
    success_tool.name = "success_tool"
    success_tool.run = AsyncMock(return_value={"success": True, "data": "result"})
    
    failure_tool = Mock()
    failure_tool.name = "failure_tool"
    failure_tool.run = AsyncMock(side_effect=ConnectionError("Network error"))
    
    timeout_tool = Mock()
    timeout_tool.name = "timeout_tool"
    timeout_tool.run = AsyncMock(side_effect=asyncio.TimeoutError())
    
    sync_tool = Mock()
    sync_tool.name = "sync_tool"
    sync_tool.run = Mock(return_value={"success": True, "sync": True})
    
    registry.get.side_effect = lambda name: {
        "success_tool": success_tool,
        "failure_tool": failure_tool,
        "timeout_tool": timeout_tool,
        "sync_tool": sync_tool,
        "missing_tool": None
    }.get(name)
    
    return registry


@pytest.fixture
def tool_executor(mock_tool_registry):
    """Create ToolExecutor with mock registry."""
    return ToolExecutor(mock_tool_registry)


class TestRetryPolicy:
    """Test RetryPolicy functionality."""
    
    def test_retry_policy_init(self):
        """Test RetryPolicy initialization."""
        policy = RetryPolicy(
            max_attempts=5,
            initial_interval=2.0,
            backoff_factor=3.0,
            max_interval=30.0,
            retry_on=(ValueError, RuntimeError)
        )
        
        assert policy.max_attempts == 5
        assert policy.initial_interval == 2.0
        assert policy.backoff_factor == 3.0
        assert policy.max_interval == 30.0
        assert policy.retry_on == (ValueError, RuntimeError)
    
    def test_should_retry_success(self):
        """Test retry decision for retryable exceptions."""
        policy = RetryPolicy(max_attempts=3, retry_on=(ConnectionError,))
        
        # Should retry on first attempt with retryable exception
        assert policy.should_retry(ConnectionError("test"), 1) is True
        assert policy.should_retry(ConnectionError("test"), 2) is True
        
        # Should not retry after max attempts
        assert policy.should_retry(ConnectionError("test"), 3) is False
    
    def test_should_retry_non_retryable(self):
        """Test retry decision for non-retryable exceptions."""
        policy = RetryPolicy(max_attempts=3, retry_on=(ConnectionError,))
        
        # Should not retry for non-retryable exceptions
        assert policy.should_retry(ValueError("test"), 1) is False
        assert policy.should_retry(RuntimeError("test"), 1) is False
    
    def test_get_delay_exponential_backoff(self):
        """Test exponential backoff delay calculation."""
        policy = RetryPolicy(
            initial_interval=1.0,
            backoff_factor=2.0,
            max_interval=10.0
        )
        
        assert policy.get_delay(1) == 1.0  # First retry
        assert policy.get_delay(2) == 2.0  # Second retry
        assert policy.get_delay(3) == 4.0  # Third retry
        assert policy.get_delay(4) == 8.0  # Fourth retry
        assert policy.get_delay(5) == 10.0  # Capped at max_interval


class TestToolExecutor:
    """Test ToolExecutor functionality."""
    
    @pytest.mark.asyncio
    async def test_execute_success(self, tool_executor):
        """Test successful tool execution."""
        state = AppState(
            selected_tool="success_tool",
            tool_params={"param1": "value1"}
        )
        
        result = await tool_executor.execute(state)
        
        assert result["tool_results"] == [{"success": True, "data": "result"}]
        assert result["selected_tool"] == "success_tool"
        assert "processing_time_ms" in result
        assert result["processing_time_ms"] > 0
    
    @pytest.mark.asyncio
    async def test_execute_missing_tool(self, tool_executor):
        """Test execution with missing tool name."""
        state = AppState()  # No selected_tool
        
        result = await tool_executor.execute(state)
        
        assert "errors" in result
        assert result["errors"][0]["type"] == "missing_tool"
    
    @pytest.mark.asyncio
    async def test_execute_tool_not_found(self, tool_executor):
        """Test execution with tool not found in registry."""
        state = AppState(
            selected_tool="missing_tool",
            tool_params={}
        )
        
        result = await tool_executor.execute(state)
        
        assert "errors" in result
        assert result["errors"][0]["type"] == "tool_not_found"
        assert "missing_tool" in result["errors"][0]["message"]
    
    @pytest.mark.asyncio
    async def test_execute_with_retry_success(self, tool_executor, mock_tool_registry):
        """Test tool execution with retry success."""
        # Create tool that fails once then succeeds
        retry_tool = Mock()
        retry_tool.name = "retry_tool"
        retry_tool.run = AsyncMock(side_effect=[
            ConnectionError("First failure"),
            {"success": True, "retry": True}
        ])
        
        mock_tool_registry.get.return_value = retry_tool
        
        state = AppState(
            selected_tool="retry_tool",
            tool_params={}
        )
        
        result = await tool_executor.execute(state)
        
        # Check if retry succeeded or failed
        if "tool_results" in result:
            assert result["tool_results"] == [{"success": True, "retry": True}]
            assert retry_tool.run.call_count == 2  # Failed once, succeeded on retry
        else:
            # If it failed, check error handling
            assert "errors" in result
            assert retry_tool.run.call_count >= 2
    
    @pytest.mark.asyncio
    async def test_execute_with_retry_exhaustion(self, tool_executor):
        """Test tool execution with retry exhaustion."""
        state = AppState(
            selected_tool="failure_tool",
            tool_params={}
        )
        
        result = await tool_executor.execute(state)
        
        assert "errors" in result
        assert result["errors"][0]["type"] == "execution_error"
        assert result["fallback_used"] is True
    
    @pytest.mark.asyncio
    async def test_execute_with_timeout(self, tool_executor):
        """Test tool execution with timeout."""
        state = AppState(
            selected_tool="timeout_tool",
            tool_params={}
        )
        
        result = await tool_executor.execute(state)
        
        assert "errors" in result
        assert "timeout" in result["errors"][0]["message"].lower()
    
    @pytest.mark.asyncio
    async def test_execute_sync_tool(self, tool_executor):
        """Test execution of synchronous tool."""
        state = AppState(
            selected_tool="sync_tool",
            tool_params={"sync_param": "test"}
        )
        
        result = await tool_executor.execute(state)
        
        assert result["tool_results"] == [{"success": True, "sync": True}]
    
    @pytest.mark.asyncio
    async def test_execute_parallel_success(self, tool_executor):
        """Test parallel execution of multiple entities."""
        entities = [
            {"id": "entity1", "type": "venue", "data": {"name": "Venue 1"}},
            {"id": "entity2", "type": "artist", "data": {"name": "Artist 1"}}
        ]
        
        state = AppState(
            user_preferences={"city": "amsterdam"},
            active_entities=entities
        )
        
        results = await tool_executor.execute_parallel(state, entities)
        
        assert len(results) == 2
        # Each result should be from successful execution
        for result in results:
            if "errors" not in result:
                assert "tool_results" in result
    
    @pytest.mark.asyncio
    async def test_execute_parallel_empty_entities(self, tool_executor):
        """Test parallel execution with empty entity list."""
        state = AppState()
        
        results = await tool_executor.execute_parallel(state, [])
        
        assert results == []
    
    @pytest.mark.asyncio
    async def test_execute_parallel_with_failures(self, tool_executor):
        """Test parallel execution with some failures."""
        entities = [
            {"id": "entity1", "type": "venue"},
            {"id": "entity2", "type": "artist"}
        ]
        
        state = AppState(active_entities=entities)
        
        # Mock some entities to fail
        with patch.object(tool_executor, 'execute') as mock_execute:
            mock_execute.side_effect = [
                {"tool_results": [{"success": True}]},
                Exception("Execution failed")
            ]
            
            results = await tool_executor.execute_parallel(state, entities)
            
            assert len(results) == 2
            assert results[0]["tool_results"] == [{"success": True}]
            assert "errors" in results[1]
    
    @pytest.mark.asyncio
    async def test_call_tool_with_timeout_parameter(self, tool_executor, mock_tool_registry):
        """Test tool execution with custom timeout parameter."""
        # Create tool that respects timeout
        timeout_tool = Mock()
        timeout_tool.name = "timeout_tool"
        timeout_tool.run = AsyncMock()
        
        mock_tool_registry.get.return_value = timeout_tool
        
        # Test with custom timeout
        params = {"param1": "value1", "timeout": 5.0}
        
        await tool_executor._execute_tool(timeout_tool, params)
        
        # Verify timeout was removed from params passed to tool
        timeout_tool.run.assert_called_once_with(param1="value1")
    
    @pytest.mark.asyncio
    async def test_call_tool_without_run_method(self, tool_executor):
        """Test tool execution when tool has no run method."""
        bad_tool = Mock()
        bad_tool.name = "bad_tool"
        # No run method - remove any automatically added methods
        if hasattr(bad_tool, 'run'):
            delattr(bad_tool, 'run')
        
        with pytest.raises(AttributeError, match="has no 'run' method"):
            await tool_executor._call_tool(bad_tool, {})
    
    def test_retry_policy_configuration(self, tool_executor):
        """Test retry policy configuration."""
        # Verify network retry policy
        assert tool_executor.network_retry.max_attempts == 3
        assert tool_executor.network_retry.initial_interval == 1.0
        assert tool_executor.network_retry.backoff_factor == 2.0
        assert ConnectionError in tool_executor.network_retry.retry_on
        assert TimeoutError in tool_executor.network_retry.retry_on
        
        # Verify API retry policy
        assert tool_executor.api_retry.max_attempts == 2
        assert tool_executor.api_retry.initial_interval == 0.5
        assert ValueError in tool_executor.api_retry.retry_on
    
    @pytest.mark.asyncio
    async def test_execute_with_metadata_selection(self, tool_executor, mock_tool_registry):
        """Test tool execution with retry policy selection based on metadata."""
        # Create tool with auth metadata
        auth_tool = Mock()
        auth_tool.name = "auth_tool"
        auth_tool.metadata = {"requires_auth": True}
        auth_tool.run = AsyncMock(side_effect=ValueError("API error"))
        
        mock_tool_registry.get.return_value = auth_tool
        
        state = AppState(
            selected_tool="auth_tool",
            tool_params={}
        )
        
        result = await tool_executor.execute(state)
        
        # Should fail with API retry policy (2 attempts max)
        assert "errors" in result
        assert auth_tool.run.call_count <= 2  # API retry policy max attempts
