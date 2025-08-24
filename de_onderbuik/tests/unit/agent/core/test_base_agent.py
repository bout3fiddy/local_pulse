"""
Unit tests for the BaseAgent and BaseOrchestratorAgent classes.

Tests the abstract base classes and their concrete implementations
to ensure proper error handling, metrics tracking, and workflow management.
"""

import asyncio
import time
from unittest.mock import Mock, patch, AsyncMock
from typing import List, Dict, Any

import pytest

from de_onderbuik.agent.core.base_agent import BaseAgent, BaseOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.agent.core.exceptions import (
    TimeoutError,
    TokenLimitExceededError,
    ValidationError
)


class ConcreteTestAgent(BaseAgent):
    """Concrete implementation of BaseAgent for testing."""
    
    def __init__(self, agent_type: str = "test_agent", 
                 capabilities: List[str] = None,
                 max_tokens: int = 1000):
        self._agent_type = agent_type
        self._capabilities = capabilities or ["test_capability"]
        self._max_tokens = max_tokens
        super().__init__()
    
    @property
    def agent_type(self) -> str:
        return self._agent_type
    
    @property
    def capabilities(self) -> List[str]:
        return self._capabilities
    
    @property
    def max_context_tokens(self) -> int:
        return self._max_tokens
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """Simple test implementation."""
        return self._create_result(
            task, TaskStatus.SUCCESS,
            result={"output": f"Processed {task.payload}"}
        )


class SlowTestAgent(ConcreteTestAgent):
    """Test agent that simulates slow execution."""
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        await asyncio.sleep(0.1)  # Simulate slow processing
        return self._create_result(
            task, TaskStatus.SUCCESS,
            result={"output": f"Processed {task.payload}"}
        )


class FailingTestAgent(ConcreteTestAgent):
    """Test agent that always fails."""
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        raise ValueError("Test failure")


class ConcreteTestOrchestrator(BaseOrchestratorAgent):
    """Concrete implementation of BaseOrchestratorAgent for testing."""
    
    @property
    def agent_type(self) -> str:
        return "test_orchestrator"
    
    @property
    def capabilities(self) -> List[str]:
        return ["orchestrate_workflow"]
    
    @property
    def max_context_tokens(self) -> int:
        return 2000
    
    @property
    def workflow_capabilities(self) -> List[str]:
        return ["multi_step_workflow", "parallel_processing"]
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """Simple orchestrator implementation."""
        return AgentResult(
            task_id=task.task_id,
            status=TaskStatus.SUCCESS,
            tokens_used=20,
            execution_time_ms=200.0,
            result={"workflow_result": "completed"}
        )


class TestBaseAgent:
    """Test the BaseAgent abstract class."""
    
    def test_initialization(self):
        """Test agent initialization."""
        agent = ConcreteTestAgent()
        
        assert agent.agent_type == "test_agent"
        assert agent.capabilities == ["test_capability"]
        assert agent.max_context_tokens == 1000
        assert agent.agent_id.startswith("test_agent_")
        # UUID hex part should be 8 characters (last part after splitting by _)
        uuid_part = agent.agent_id.split("_")[-1]
        assert len(uuid_part) == 8
        assert agent.token_counter is not None
        
        # Check initial metrics
        metrics = agent.get_metrics()
        assert metrics['total_executions'] == 0
        assert metrics['successful_executions'] == 0
        assert metrics['failed_executions'] == 0
        assert metrics['total_tokens_used'] == 0
        assert metrics['average_execution_time_ms'] == 0.0
    
    def test_custom_initialization(self):
        """Test agent initialization with custom parameters."""
        agent = ConcreteTestAgent(
            agent_type="custom_agent",
            capabilities=["cap1", "cap2"],
            max_tokens=2000
        )
        
        assert agent.agent_type == "custom_agent"
        assert agent.capabilities == ["cap1", "cap2"]
        assert agent.max_context_tokens == 2000
    
    @pytest.mark.asyncio
    async def test_successful_execution(self):
        """Test successful task execution."""
        agent = ConcreteTestAgent()
        
        task = AgentTask(
            task_id="test-001",
            capability="test_capability",
            payload={"input": "test data"}
        )
        
        result = await agent.execute(task)
        
        assert result.task_id == "test-001"
        assert result.status == TaskStatus.SUCCESS
        assert result.tokens_used > 0  # Should have some tokens
        assert result.execution_time_ms > 0
        assert result.result["output"] == "Processed {'input': 'test data'}"
        assert result.metadata["agent_type"] == "test_agent"
        assert result.metadata["agent_id"] == agent.agent_id
        
        # Check metrics updated
        metrics = agent.get_metrics()
        assert metrics['total_executions'] == 1
        assert metrics['successful_executions'] == 1
        assert metrics['failed_executions'] == 0
        assert metrics['total_tokens_used'] > 0
        assert metrics['average_execution_time_ms'] > 0
    
    @pytest.mark.asyncio
    async def test_capability_validation_failure(self):
        """Test task execution with unsupported capability."""
        agent = ConcreteTestAgent(capabilities=["supported_cap"])
        
        task = AgentTask(
            task_id="test-002",
            capability="unsupported_cap",
            payload={"input": "test"}
        )
        
        result = await agent.execute(task)
        
        assert result.task_id == "test-002"
        assert result.status == TaskStatus.FAILURE
        assert "not supported" in result.error
        assert result.result is None
        
        # Check metrics
        metrics = agent.get_metrics()
        assert metrics['total_executions'] == 1
        assert metrics['successful_executions'] == 0
        assert metrics['failed_executions'] == 1
    
    @pytest.mark.asyncio
    async def test_token_limit_exceeded(self):
        """Test execution with token limit exceeded."""
        agent = ConcreteTestAgent(max_tokens=1)  # Very low limit
        
        task = AgentTask(
            task_id="test-003",
            capability="test_capability",
            payload={"input": "This is a very long input that should exceed the token limit"}
        )
        
        with pytest.raises(TokenLimitExceededError) as exc_info:
            await agent.execute(task)
        
        error = exc_info.value
        assert error.agent_type == "test_agent"
        assert error.task_id == "test-003"
        assert error.tokens_used > 1
        assert error.limit == 1
    
    @pytest.mark.asyncio
    async def test_timeout_error(self):
        """Test execution timeout."""
        agent = SlowTestAgent()
        
        task = AgentTask(
            task_id="test-004",
            capability="test_capability",
            payload={"input": "test"},
            timeout_seconds=0.05  # Very short timeout
        )
        
        with pytest.raises(TimeoutError) as exc_info:
            await agent.execute(task)
        
        error = exc_info.value
        assert error.agent_type == "test_agent"
        assert error.task_id == "test-004"
        assert error.timeout_seconds == 0.05
        
        # Check metrics
        metrics = agent.get_metrics()
        assert metrics['total_executions'] == 1
        assert metrics['failed_executions'] == 1
    
    @pytest.mark.asyncio
    async def test_internal_exception_handling(self):
        """Test handling of exceptions in _execute_internal."""
        agent = FailingTestAgent()
        
        task = AgentTask(
            task_id="test-005",
            capability="test_capability",
            payload={"input": "test"}
        )
        
        result = await agent.execute(task)
        
        assert result.task_id == "test-005"
        assert result.status == TaskStatus.FAILURE
        assert result.error == "Test failure"
        assert result.error_type == "ValueError"
        assert result.result is None
        
        # Check metrics
        metrics = agent.get_metrics()
        assert metrics['total_executions'] == 1
        assert metrics['failed_executions'] == 1
    
    def test_validate_task(self):
        """Test task validation."""
        agent = ConcreteTestAgent(capabilities=["cap1", "cap2"])
        
        valid_task = AgentTask(
            task_id="valid",
            capability="cap1",
            payload={}
        )
        
        invalid_task = AgentTask(
            task_id="invalid",
            capability="cap3",
            payload={}
        )
        
        assert agent.validate_task(valid_task) is True
        assert agent.validate_task(invalid_task) is False
    
    def test_create_result(self):
        """Test result creation."""
        agent = ConcreteTestAgent()
        
        task = AgentTask(
            task_id="result-test",
            capability="test_capability",
            payload={"input": "test"}
        )
        
        result = agent._create_result(
            task, TaskStatus.SUCCESS,
            result={"output": "success"},
            error=None,
            error_type=None
        )
        
        assert result.task_id == "result-test"
        assert result.status == TaskStatus.SUCCESS
        assert result.tokens_used > 0  # Should count result tokens
        assert result.result == {"output": "success"}
        assert result.error is None
        assert result.metadata["agent_type"] == "test_agent"
        assert "input_tokens" in result.metadata
    
    def test_metrics_tracking(self):
        """Test metrics tracking across multiple executions."""
        agent = ConcreteTestAgent()
        
        # Initial state
        metrics = agent.get_metrics()
        assert all(v == 0 for k, v in metrics.items())
        
        # Simulate some executions
        agent._metrics['total_executions'] = 5
        agent._metrics['successful_executions'] = 3
        agent._metrics['failed_executions'] = 2
        agent._metrics['total_tokens_used'] = 150
        
        # Test update metrics
        mock_result = AgentResult(
            task_id="test",
            status=TaskStatus.SUCCESS,
            tokens_used=50,
            execution_time_ms=200.0
        )
        
        agent._update_metrics(mock_result, 200.0)
        
        updated_metrics = agent.get_metrics()
        # total_executions is not incremented by _update_metrics, only by execute()
        assert updated_metrics['total_executions'] == 5
        assert updated_metrics['successful_executions'] == 4
        assert updated_metrics['failed_executions'] == 2
        assert updated_metrics['total_tokens_used'] == 200
        assert updated_metrics['average_execution_time_ms'] > 0
    
    def test_reset_metrics(self):
        """Test metrics reset functionality."""
        agent = ConcreteTestAgent()
        
        # Set some metrics
        agent._metrics['total_executions'] = 10
        agent._metrics['successful_executions'] = 8
        agent._metrics['total_tokens_used'] = 500
        
        # Reset
        agent.reset_metrics()
        
        metrics = agent.get_metrics()
        assert all(v == 0 for v in metrics.values())


class TestBaseOrchestratorAgent:
    """Test the BaseOrchestratorAgent class."""
    
    def test_orchestrator_initialization(self):
        """Test orchestrator initialization."""
        orchestrator = ConcreteTestOrchestrator()
        
        assert orchestrator.agent_type == "test_orchestrator"
        assert orchestrator.capabilities == ["orchestrate_workflow"]
        assert orchestrator.workflow_capabilities == ["multi_step_workflow", "parallel_processing"]
        assert orchestrator.max_context_tokens == 2000
        
        # Check workflow metrics
        workflow_metrics = orchestrator.get_workflow_metrics()
        assert workflow_metrics['total_workflows'] == 0
        assert workflow_metrics['successful_workflows'] == 0
        assert workflow_metrics['failed_workflows'] == 0
        assert workflow_metrics['average_sub_agents_per_workflow'] == 0.0
    
    def test_sub_agent_registration(self):
        """Test sub-agent registration and retrieval."""
        orchestrator = ConcreteTestOrchestrator()
        sub_agent = ConcreteTestAgent(agent_type="sub_agent")
        
        # Register sub-agent
        orchestrator.register_sub_agent("test_capability", sub_agent)
        
        # Retrieve sub-agent
        retrieved = orchestrator.get_sub_agent("test_capability")
        assert retrieved is sub_agent
        
        # Test non-existent capability
        assert orchestrator.get_sub_agent("non_existent") is None
    
    @pytest.mark.asyncio
    async def test_workflow_execution_success(self):
        """Test successful workflow execution."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Register sub-agents
        agent1 = ConcreteTestAgent(agent_type="agent1", capabilities=["cap1"])
        agent2 = ConcreteTestAgent(agent_type="agent2", capabilities=["cap2"])
        
        orchestrator.register_sub_agent("cap1", agent1)
        orchestrator.register_sub_agent("cap2", agent2)
        
        # Create tasks
        tasks = [
            AgentTask(task_id="task1", capability="cap1", payload={"data": "1"}),
            AgentTask(task_id="task2", capability="cap2", payload={"data": "2"})
        ]
        
        # Execute workflow
        results = await orchestrator.execute_workflow(tasks)
        
        assert len(results) == 2
        assert all(r.status == TaskStatus.SUCCESS for r in results)
        assert results[0].task_id == "task1"
        assert results[1].task_id == "task2"
        
        # Check workflow metrics
        workflow_metrics = orchestrator.get_workflow_metrics()
        assert workflow_metrics['total_workflows'] == 1
        assert workflow_metrics['successful_workflows'] == 1
        assert workflow_metrics['failed_workflows'] == 0
        assert workflow_metrics['average_sub_agents_per_workflow'] == 2.0
    
    @pytest.mark.asyncio
    async def test_workflow_execution_missing_agent(self):
        """Test workflow execution with missing sub-agent."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Don't register any sub-agents
        tasks = [
            AgentTask(task_id="task1", capability="missing_cap", payload={"data": "1"})
        ]
        
        results = await orchestrator.execute_workflow(tasks)
        
        assert len(results) == 1
        assert results[0].status == TaskStatus.FAILURE
        assert "No sub-agent available" in results[0].error
        
        # Check workflow metrics
        workflow_metrics = orchestrator.get_workflow_metrics()
        assert workflow_metrics['total_workflows'] == 1
        assert workflow_metrics['successful_workflows'] == 0
        assert workflow_metrics['failed_workflows'] == 1
    
    @pytest.mark.asyncio
    async def test_workflow_execution_partial_failure(self):
        """Test workflow execution with some task failures."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Register one working and one failing agent
        working_agent = ConcreteTestAgent(capabilities=["working"])
        failing_agent = FailingTestAgent(capabilities=["failing"])
        
        orchestrator.register_sub_agent("working", working_agent)
        orchestrator.register_sub_agent("failing", failing_agent)
        
        tasks = [
            AgentTask(task_id="task1", capability="working", payload={"data": "1"}),
            AgentTask(task_id="task2", capability="failing", payload={"data": "2"})
        ]
        
        results = await orchestrator.execute_workflow(tasks)
        
        assert len(results) == 2
        assert results[0].status == TaskStatus.SUCCESS
        assert results[1].status == TaskStatus.FAILURE
        
        # Workflow should be marked as failed due to partial failure
        workflow_metrics = orchestrator.get_workflow_metrics()
        assert workflow_metrics['failed_workflows'] == 1
        assert workflow_metrics['successful_workflows'] == 0
    
    @pytest.mark.asyncio
    async def test_workflow_execution_exception(self):
        """Test workflow execution with unexpected exception."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Mock sub-agent that raises exception
        mock_agent = Mock()
        mock_agent.execute = AsyncMock(side_effect=RuntimeError("Unexpected error"))
        
        orchestrator.register_sub_agent("test_cap", mock_agent)
        
        tasks = [
            AgentTask(task_id="task1", capability="test_cap", payload={"data": "1"})
        ]
        
        results = await orchestrator.execute_workflow(tasks)
        
        assert len(results) == 1
        assert results[0].status == TaskStatus.FAILURE
        assert "Unexpected error" in results[0].error
    
    def test_get_all_metrics(self):
        """Test comprehensive metrics retrieval."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Register sub-agents
        agent1 = ConcreteTestAgent(agent_type="agent1")
        agent2 = ConcreteTestAgent(agent_type="agent2")
        
        orchestrator.register_sub_agent("cap1", agent1)
        orchestrator.register_sub_agent("cap2", agent2)
        
        # Simulate some metrics
        agent1._metrics['total_executions'] = 5
        agent2._metrics['total_executions'] = 3
        
        all_metrics = orchestrator.get_all_metrics()
        
        assert 'agent_metrics' in all_metrics
        assert 'workflow_metrics' in all_metrics
        assert 'sub_agents' in all_metrics
        
        assert 'cap1' in all_metrics['sub_agents']
        assert 'cap2' in all_metrics['sub_agents']
        assert all_metrics['sub_agents']['cap1']['total_executions'] == 5
        assert all_metrics['sub_agents']['cap2']['total_executions'] == 3
    
    def test_workflow_metrics_calculation(self):
        """Test workflow metrics calculation."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Simulate successful workflow
        successful_results = [
            AgentResult("task1", TaskStatus.SUCCESS, 10, 100.0),
            AgentResult("task2", TaskStatus.SUCCESS, 15, 150.0)
        ]
        
        # Increment total_workflows first (as would happen in execute_workflow)
        orchestrator._workflow_metrics['total_workflows'] += 1
        orchestrator._update_workflow_metrics(successful_results, 2, 250.0)
        
        metrics = orchestrator.get_workflow_metrics()
        assert metrics['total_workflows'] == 1
        assert metrics['successful_workflows'] == 1
        assert metrics['failed_workflows'] == 0
        assert metrics['average_sub_agents_per_workflow'] == 2.0
        
        # Simulate failed workflow
        failed_results = [
            AgentResult("task3", TaskStatus.SUCCESS, 10, 100.0),
            AgentResult("task4", TaskStatus.FAILURE, 5, 50.0)
        ]
        
        # Increment total_workflows for second workflow
        orchestrator._workflow_metrics['total_workflows'] += 1
        orchestrator._update_workflow_metrics(failed_results, 2, 150.0)
        
        updated_metrics = orchestrator.get_workflow_metrics()
        assert updated_metrics['total_workflows'] == 2
        assert updated_metrics['successful_workflows'] == 1
        assert updated_metrics['failed_workflows'] == 1
        assert updated_metrics['average_sub_agents_per_workflow'] == 2.0


class TestIntegration:
    """Integration tests for base agent classes."""
    
    @pytest.mark.asyncio
    async def test_agent_orchestrator_integration(self):
        """Test integration between agents and orchestrator."""
        # Create orchestrator
        orchestrator = ConcreteTestOrchestrator()
        
        # Create specialized agents
        image_agent = ConcreteTestAgent(
            agent_type="image_processor",
            capabilities=["image_processing"]
        )
        
        text_agent = ConcreteTestAgent(
            agent_type="text_processor", 
            capabilities=["text_processing"]
        )
        
        # Register agents
        orchestrator.register_sub_agent("image_processing", image_agent)
        orchestrator.register_sub_agent("text_processing", text_agent)
        
        # Create workflow tasks
        tasks = [
            AgentTask(
                task_id="img-001",
                capability="image_processing",
                payload={"image_url": "test.jpg"}
            ),
            AgentTask(
                task_id="text-001",
                capability="text_processing",
                payload={"text": "Process this text"}
            )
        ]
        
        # Execute workflow
        results = await orchestrator.execute_workflow(tasks)
        
        # Verify results
        assert len(results) == 2
        assert all(r.status == TaskStatus.SUCCESS for r in results)
        
        # Verify individual agent metrics were updated
        img_metrics = image_agent.get_metrics()
        text_metrics = text_agent.get_metrics()
        
        assert img_metrics['total_executions'] == 1
        assert text_metrics['total_executions'] == 1
        
        # Verify orchestrator metrics
        workflow_metrics = orchestrator.get_workflow_metrics()
        assert workflow_metrics['successful_workflows'] == 1
        
        # Verify comprehensive metrics
        all_metrics = orchestrator.get_all_metrics()
        assert len(all_metrics['sub_agents']) == 2
    
    @pytest.mark.asyncio
    async def test_error_propagation(self):
        """Test error propagation through the system."""
        orchestrator = ConcreteTestOrchestrator()
        
        # Register a failing agent
        failing_agent = FailingTestAgent(capabilities=["failing_task"])
        orchestrator.register_sub_agent("failing_task", failing_agent)
        
        tasks = [
            AgentTask(
                task_id="fail-001",
                capability="failing_task",
                payload={"data": "test"}
            )
        ]
        
        results = await orchestrator.execute_workflow(tasks)
        
        # Error should be captured in result
        assert len(results) == 1
        assert results[0].status == TaskStatus.FAILURE
        assert results[0].error == "Test failure"
        assert results[0].error_type == "ValueError"
        
        # Both agent and orchestrator should track the failure
        agent_metrics = failing_agent.get_metrics()
        workflow_metrics = orchestrator.get_workflow_metrics()
        
        assert agent_metrics['failed_executions'] == 1
        assert workflow_metrics['failed_workflows'] == 1
