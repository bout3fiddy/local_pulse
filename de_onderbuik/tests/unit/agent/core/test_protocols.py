"""
Unit tests for the protocols module.

Tests all data structures, enums, and protocol definitions
to ensure correct behavior and serialization.
"""

import json
import time
from dataclasses import asdict
from typing import get_type_hints

import pytest

from de_onderbuik.agent.core.protocols import (
    AgentResult,
    AgentTask,
    BaseAgentState,
    OrchestratorRequest,
    RequestType,
    TaskStatus,
)


class TestTaskStatus:
    """Test TaskStatus enum."""
    
    def test_all_status_values_exist(self):
        """Test that all required status values are defined."""
        expected_values = ["success", "failure", "partial", "timeout", "retry"]
        actual_values = [status.value for status in TaskStatus]
        
        assert set(expected_values) == set(actual_values)
    
    def test_status_enum_values(self):
        """Test individual enum value access."""
        assert TaskStatus.SUCCESS.value == "success"
        assert TaskStatus.FAILURE.value == "failure"
        assert TaskStatus.PARTIAL.value == "partial"
        assert TaskStatus.TIMEOUT.value == "timeout"
        assert TaskStatus.RETRY.value == "retry"
    
    def test_status_enum_comparison(self):
        """Test enum comparison operations."""
        assert TaskStatus.SUCCESS == TaskStatus.SUCCESS
        assert TaskStatus.SUCCESS != TaskStatus.FAILURE
        assert TaskStatus.SUCCESS is TaskStatus.SUCCESS


class TestRequestType:
    """Test RequestType enum."""
    
    def test_all_request_types_exist(self):
        """Test that all required request types are defined."""
        expected_types = [
            "image_processing",
            "conversational_query",
            "enrichment_request"
        ]
        actual_types = [req_type.value for req_type in RequestType]
        
        assert set(expected_types) == set(actual_types)
    
    def test_request_type_values(self):
        """Test individual enum value access."""
        assert RequestType.IMAGE_PROCESSING.value == "image_processing"
        assert RequestType.CONVERSATIONAL_QUERY.value == "conversational_query"
        assert RequestType.ENRICHMENT_REQUEST.value == "enrichment_request"


class TestAgentTask:
    """Test AgentTask dataclass."""
    
    def test_task_initialization_required_fields(self):
        """Test initialization with only required fields."""
        task = AgentTask(
            task_id="test-123",
            capability="test_capability",
            payload={"key": "value"}
        )
        
        assert task.task_id == "test-123"
        assert task.capability == "test_capability"
        assert task.payload == {"key": "value"}
        assert task.context_limit == 500  # default
        assert task.timeout_seconds == 30.0  # default
        assert task.retry_count == 0  # default
        assert task.max_retries == 3  # default
    
    def test_task_initialization_all_fields(self):
        """Test initialization with all fields specified."""
        task = AgentTask(
            task_id="test-456",
            capability="custom_capability",
            payload={"data": [1, 2, 3]},
            context_limit=1000,
            timeout_seconds=60.0,
            retry_count=2,
            max_retries=5
        )
        
        assert task.task_id == "test-456"
        assert task.capability == "custom_capability"
        assert task.payload == {"data": [1, 2, 3]}
        assert task.context_limit == 1000
        assert task.timeout_seconds == 60.0
        assert task.retry_count == 2
        assert task.max_retries == 5
    
    def test_task_serialization(self):
        """Test dataclass serialization to dictionary."""
        task = AgentTask(
            task_id="serialize-test",
            capability="test",
            payload={"nested": {"data": "value"}}
        )
        
        task_dict = asdict(task)
        
        assert isinstance(task_dict, dict)
        assert task_dict["task_id"] == "serialize-test"
        assert task_dict["capability"] == "test"
        assert task_dict["payload"] == {"nested": {"data": "value"}}
        assert "context_limit" in task_dict
        assert "timeout_seconds" in task_dict
    
    def test_task_json_serialization(self):
        """Test JSON serialization and deserialization."""
        task = AgentTask(
            task_id="json-test",
            capability="test",
            payload={"key": "value"}
        )
        
        # Serialize to JSON
        task_json = json.dumps(asdict(task))
        
        # Deserialize from JSON
        task_data = json.loads(task_json)
        reconstructed_task = AgentTask(**task_data)
        
        assert reconstructed_task.task_id == task.task_id
        assert reconstructed_task.capability == task.capability
        assert reconstructed_task.payload == task.payload


class TestAgentResult:
    """Test AgentResult dataclass."""
    
    def test_result_initialization_success(self):
        """Test initialization for successful result."""
        result = AgentResult(
            task_id="result-123",
            status=TaskStatus.SUCCESS,
            tokens_used=100,
            execution_time_ms=1500.5,
            result={"output": "success"}
        )
        
        assert result.task_id == "result-123"
        assert result.status == TaskStatus.SUCCESS
        assert result.tokens_used == 100
        assert result.execution_time_ms == 1500.5
        assert result.result == {"output": "success"}
        assert result.error is None
        assert result.error_type is None
        assert result.metadata is None
    
    def test_result_initialization_failure(self):
        """Test initialization for failed result."""
        result = AgentResult(
            task_id="result-456",
            status=TaskStatus.FAILURE,
            tokens_used=50,
            execution_time_ms=500.0,
            error="Test error message",
            error_type="ValueError",
            metadata={"attempts": 3}
        )
        
        assert result.task_id == "result-456"
        assert result.status == TaskStatus.FAILURE
        assert result.tokens_used == 50
        assert result.execution_time_ms == 500.0
        assert result.result is None
        assert result.error == "Test error message"
        assert result.error_type == "ValueError"
        assert result.metadata == {"attempts": 3}
    
    def test_result_with_partial_status(self):
        """Test result with partial completion status."""
        result = AgentResult(
            task_id="partial-test",
            status=TaskStatus.PARTIAL,
            tokens_used=200,
            execution_time_ms=2000.0,
            result={"completed": ["task1"], "pending": ["task2"]},
            metadata={"progress": 0.5}
        )
        
        assert result.status == TaskStatus.PARTIAL
        assert result.result["completed"] == ["task1"]
        assert result.metadata["progress"] == 0.5
    
    def test_result_serialization(self):
        """Test dataclass serialization with enum handling."""
        result = AgentResult(
            task_id="serialize-result",
            status=TaskStatus.SUCCESS,
            tokens_used=75,
            execution_time_ms=1000.0
        )
        
        # Serialize to dict
        result_dict = asdict(result)
        
        # Check that enum is serialized properly
        assert result_dict["status"] == TaskStatus.SUCCESS
        
        # For JSON serialization, we need to handle the enum
        result_dict["status"] = result_dict["status"].value
        result_json = json.dumps(result_dict)
        
        # Deserialize
        loaded_dict = json.loads(result_json)
        loaded_dict["status"] = TaskStatus(loaded_dict["status"])
        reconstructed = AgentResult(**loaded_dict)
        
        assert reconstructed.task_id == result.task_id
        assert reconstructed.status == result.status


class TestOrchestratorRequest:
    """Test OrchestratorRequest dataclass."""
    
    def test_request_initialization_minimal(self):
        """Test initialization with minimal required fields."""
        request = OrchestratorRequest(
            request_id="req-001",
            request_type=RequestType.IMAGE_PROCESSING,
            source="api",
            payload={"image_url": "test.jpg"}
        )
        
        assert request.request_id == "req-001"
        assert request.request_type == RequestType.IMAGE_PROCESSING
        assert request.source == "api"
        assert request.payload == {"image_url": "test.jpg"}
        assert request.user_context is None
        assert request.timestamp is not None
        assert isinstance(request.timestamp, float)
    
    def test_request_initialization_complete(self):
        """Test initialization with all fields."""
        test_time = time.time()
        request = OrchestratorRequest(
            request_id="req-002",
            request_type=RequestType.CONVERSATIONAL_QUERY,
            source="whatsapp",
            payload={"query": "What events are happening?"},
            user_context={"user_id": "user123", "location": "NYC"},
            timestamp=test_time
        )
        
        assert request.request_id == "req-002"
        assert request.request_type == RequestType.CONVERSATIONAL_QUERY
        assert request.source == "whatsapp"
        assert request.payload == {"query": "What events are happening?"}
        assert request.user_context == {"user_id": "user123", "location": "NYC"}
        assert request.timestamp == test_time
    
    def test_request_source_validation(self):
        """Test various source values."""
        sources = ["whatsapp", "api", "cli", "custom_source"]
        
        for source in sources:
            request = OrchestratorRequest(
                request_id=f"req-{source}",
                request_type=RequestType.ENRICHMENT_REQUEST,
                source=source,
                payload={}
            )
            assert request.source == source
    
    def test_request_timestamp_default(self):
        """Test that timestamp is automatically set if not provided."""
        before_time = time.time()
        request = OrchestratorRequest(
            request_id="timestamp-test",
            request_type=RequestType.IMAGE_PROCESSING,
            source="api",
            payload={}
        )
        after_time = time.time()
        
        assert before_time <= request.timestamp <= after_time


class TestBaseAgentState:
    """Test BaseAgentState TypedDict."""
    
    def test_state_type_annotations(self):
        """Test that TypedDict has correct type annotations."""
        hints = get_type_hints(BaseAgentState)
        
        # Check required fields exist
        assert "task_id" in hints
        assert "agent_type" in hints
        assert "capability" in hints
        assert "payload" in hints
        assert "status" in hints
        assert "tokens_used" in hints
        assert "execution_time_ms" in hints
        
        # Check optional fields
        assert "result" in hints
        assert "error" in hints
        assert "error_type" in hints
        
        # Check new fields
        assert "timeout_at" in hints
        assert "retry_attempts" in hints
        
        # Check metadata fields
        assert "metadata" in hints
        assert "created_at" in hints
        assert "updated_at" in hints
    
    def test_state_creation(self):
        """Test creating a state dictionary."""
        state: BaseAgentState = {
            "task_id": "state-test",
            "agent_type": "test_agent",
            "capability": "test_capability",
            "payload": {"test": "data"},
            "status": TaskStatus.SUCCESS.value,
            "tokens_used": 100,
            "execution_time_ms": 1500.0,
            "context": {"key": "value"},
            "context_limit": 500,
            "retry_count": 0,
            "max_retries": 3,
            "timeout_at": time.time() + 30,
            "retry_attempts": 0,
            "created_at": time.time(),
            "updated_at": time.time()
        }
        
        assert state["task_id"] == "state-test"
        assert state["agent_type"] == "test_agent"
        assert state["status"] == "success"
    
    def test_state_partial_creation(self):
        """Test that TypedDict allows partial creation (total=False)."""
        # This should be valid since total=False
        partial_state: BaseAgentState = {
            "task_id": "partial-test",
            "status": "pending"
        }
        
        assert partial_state["task_id"] == "partial-test"
        assert partial_state["status"] == "pending"
        assert "agent_type" not in partial_state
    
    def test_state_json_serialization(self):
        """Test that state can be serialized to JSON."""
        state: BaseAgentState = {
            "task_id": "json-state",
            "agent_type": "serializer",
            "payload": {"nested": {"data": [1, 2, 3]}},
            "status": "success",
            "tokens_used": 50,
            "execution_time_ms": 750.5,
            "result": {"output": "test"},
            "created_at": time.time()
        }
        
        # Should be JSON serializable
        json_str = json.dumps(state)
        loaded_state = json.loads(json_str)
        
        assert loaded_state["task_id"] == state["task_id"]
        assert loaded_state["payload"] == state["payload"]
        assert loaded_state["result"] == state["result"]


class TestIntegration:
    """Integration tests for protocol components working together."""
    
    def test_task_to_result_flow(self):
        """Test creating a task and generating a result from it."""
        # Create a task
        task = AgentTask(
            task_id="integration-001",
            capability="process_data",
            payload={"input": "test data"}
        )
        
        # Simulate processing and create result
        start_time = time.time()
        # Simulate some processing
        time.sleep(0.01)
        execution_time = (time.time() - start_time) * 1000
        
        result = AgentResult(
            task_id=task.task_id,
            status=TaskStatus.SUCCESS,
            tokens_used=25,
            execution_time_ms=execution_time,
            result={"processed": task.payload["input"].upper()}
        )
        
        assert result.task_id == task.task_id
        assert result.status == TaskStatus.SUCCESS
        assert result.result["processed"] == "TEST DATA"
    
    def test_orchestrator_request_to_task(self):
        """Test converting orchestrator request to agent task."""
        request = OrchestratorRequest(
            request_id="orch-001",
            request_type=RequestType.ENRICHMENT_REQUEST,
            source="api",
            payload={"venue": "Madison Square Garden"},
            user_context={"user_id": "test_user"}
        )
        
        # Convert to task
        task = AgentTask(
            task_id=f"task-{request.request_id}",
            capability=request.request_type.value,
            payload={
                **request.payload,
                "user_context": request.user_context
            }
        )
        
        assert task.capability == "enrichment_request"
        assert task.payload["venue"] == "Madison Square Garden"
        assert task.payload["user_context"]["user_id"] == "test_user"
    
    def test_state_from_task(self):
        """Test creating agent state from task."""
        task = AgentTask(
            task_id="state-task-001",
            capability="analyze",
            payload={"data": "input"},
            context_limit=1000,
            timeout_seconds=45.0
        )
        
        current_time = time.time()
        state: BaseAgentState = {
            "task_id": task.task_id,
            "agent_type": "analyzer",
            "capability": task.capability,
            "payload": task.payload,
            "status": TaskStatus.SUCCESS.value,
            "tokens_used": 0,
            "execution_time_ms": 0.0,
            "context": {},
            "context_limit": task.context_limit,
            "retry_count": task.retry_count,
            "max_retries": task.max_retries,
            "timeout_at": current_time + task.timeout_seconds,
            "retry_attempts": 0,
            "created_at": current_time,
            "updated_at": current_time
        }
        
        assert state["task_id"] == task.task_id
        assert state["capability"] == task.capability
        assert state["context_limit"] == 1000
        assert state["timeout_at"] > current_time
