"""
Unit tests for the exceptions module.

Tests the error hierarchy and custom exception behavior
to ensure proper error handling throughout the system.
"""

import time
from unittest.mock import patch

import pytest

from de_onderbuik.agent.core.exceptions import (
    AgentError,
    ResourceUnavailableError,
    RetryableError,
    TimeoutError,
    TokenLimitExceededError,
    ValidationError,
)


class TestAgentError:
    """Test the base AgentError exception."""
    
    def test_agent_error_initialization(self):
        """Test basic initialization of AgentError."""
        error = AgentError(
            agent_type="test_agent",
            task_id="task-123",
            message="Test error message"
        )
        
        assert error.agent_type == "test_agent"
        assert error.task_id == "task-123"
        assert str(error) == "[test_agent] Task task-123: Test error message"
        assert isinstance(error.timestamp, float)
        assert error.timestamp > 0
    
    def test_agent_error_timestamp(self):
        """Test that timestamp is set correctly."""
        before_time = time.time()
        error = AgentError("agent", "task", "message")
        after_time = time.time()
        
        assert before_time <= error.timestamp <= after_time
    
    def test_agent_error_inheritance(self):
        """Test that AgentError inherits from Exception."""
        error = AgentError("agent", "task", "message")
        assert isinstance(error, Exception)
        assert isinstance(error, AgentError)
    
    def test_agent_error_string_representation(self):
        """Test string representation format."""
        error = AgentError(
            agent_type="analyzer",
            task_id="analyze-001",
            message="Analysis failed"
        )
        
        expected = "[analyzer] Task analyze-001: Analysis failed"
        assert str(error) == expected
    
    def test_agent_error_raise_and_catch(self):
        """Test raising and catching AgentError."""
        with pytest.raises(AgentError) as exc_info:
            raise AgentError("test", "123", "Error occurred")
        
        error = exc_info.value
        assert error.agent_type == "test"
        assert error.task_id == "123"
        assert "Error occurred" in str(error)


class TestRetryableError:
    """Test the RetryableError class."""
    
    def test_retryable_error_defaults(self):
        """Test default values for retry parameters."""
        error = RetryableError(
            agent_type="retry_agent",
            task_id="retry-001",
            message="Temporary failure"
        )
        
        assert error.max_retries == 3
        assert error.backoff_seconds == 1.0
        assert error.agent_type == "retry_agent"
        assert error.task_id == "retry-001"
    
    def test_retryable_error_custom_values(self):
        """Test custom retry parameters."""
        error = RetryableError(
            agent_type="custom_agent",
            task_id="custom-001",
            message="Custom retry error",
            max_retries=5,
            backoff_seconds=2.5
        )
        
        assert error.max_retries == 5
        assert error.backoff_seconds == 2.5
    
    def test_retryable_error_inheritance(self):
        """Test inheritance chain."""
        error = RetryableError("agent", "task", "message")
        
        assert isinstance(error, Exception)
        assert isinstance(error, AgentError)
        assert isinstance(error, RetryableError)
    
    def test_retryable_error_partial_override(self):
        """Test overriding only one retry parameter."""
        error1 = RetryableError(
            agent_type="agent1",
            task_id="task1",
            message="Error 1",
            max_retries=10
        )
        assert error1.max_retries == 10
        assert error1.backoff_seconds == 1.0  # default
        
        error2 = RetryableError(
            agent_type="agent2",
            task_id="task2",
            message="Error 2",
            backoff_seconds=5.0
        )
        assert error2.max_retries == 3  # default
        assert error2.backoff_seconds == 5.0


class TestTimeoutError:
    """Test the TimeoutError class."""
    
    def test_timeout_error_initialization(self):
        """Test TimeoutError initialization."""
        error = TimeoutError(
            agent_type="slow_agent",
            task_id="timeout-001",
            timeout_seconds=30.0
        )
        
        assert error.agent_type == "slow_agent"
        assert error.task_id == "timeout-001"
        assert error.timeout_seconds == 30.0
        assert "exceeded timeout of 30.0 seconds" in str(error)
    
    def test_timeout_error_message_format(self):
        """Test the auto-generated message format."""
        error = TimeoutError("agent", "task", 45.5)
        expected_message = "[agent] Task task: Task execution exceeded timeout of 45.5 seconds"
        assert str(error) == expected_message
    
    def test_timeout_error_inheritance(self):
        """Test inheritance from AgentError."""
        error = TimeoutError("agent", "task", 10.0)
        
        assert isinstance(error, Exception)
        assert isinstance(error, AgentError)
        assert isinstance(error, TimeoutError)
        assert not isinstance(error, RetryableError)


class TestValidationError:
    """Test the ValidationError class."""
    
    def test_validation_error_initialization(self):
        """Test ValidationError initialization."""
        error = ValidationError(
            agent_type="validator",
            task_id="validate-001",
            field="email",
            reason="Invalid email format"
        )
        
        assert error.agent_type == "validator"
        assert error.task_id == "validate-001"
        assert error.field == "email"
        assert error.reason == "Invalid email format"
        assert "Validation failed for field 'email'" in str(error)
        assert "Invalid email format" in str(error)
    
    def test_validation_error_message_format(self):
        """Test the auto-generated message format."""
        error = ValidationError(
            agent_type="input_validator",
            task_id="val-123",
            field="age",
            reason="Must be a positive integer"
        )
        
        expected = "[input_validator] Task val-123: Validation failed for field 'age': Must be a positive integer"
        assert str(error) == expected
    
    def test_validation_error_various_fields(self):
        """Test validation errors for different field types."""
        test_cases = [
            ("username", "Cannot contain special characters"),
            ("password", "Must be at least 8 characters"),
            ("date", "Invalid date format"),
            ("payload.nested.field", "Required field missing")
        ]
        
        for field, reason in test_cases:
            error = ValidationError("agent", "task", field, reason)
            assert error.field == field
            assert error.reason == reason
            assert f"field '{field}'" in str(error)
            assert reason in str(error)


class TestResourceUnavailableError:
    """Test the ResourceUnavailableError class."""
    
    def test_resource_error_basic(self):
        """Test basic ResourceUnavailableError."""
        error = ResourceUnavailableError(
            agent_type="resource_agent",
            task_id="resource-001",
            resource_name="database"
        )
        
        assert error.agent_type == "resource_agent"
        assert error.task_id == "resource-001"
        assert error.resource_name == "database"
        assert "Resource 'database' is unavailable" in str(error)
    
    def test_resource_error_with_reason(self):
        """Test ResourceUnavailableError with reason."""
        error = ResourceUnavailableError(
            agent_type="db_agent",
            task_id="db-001",
            resource_name="PostgreSQL",
            reason="Connection timeout"
        )
        
        assert error.resource_name == "PostgreSQL"
        assert "Resource 'PostgreSQL' is unavailable: Connection timeout" in str(error)
    
    def test_resource_error_inheritance(self):
        """Test that ResourceUnavailableError is retryable."""
        error = ResourceUnavailableError(
            agent_type="agent",
            task_id="task",
            resource_name="API"
        )
        
        assert isinstance(error, Exception)
        assert isinstance(error, AgentError)
        assert isinstance(error, RetryableError)
        assert isinstance(error, ResourceUnavailableError)
        
        # Should have retry properties
        assert hasattr(error, 'max_retries')
        assert hasattr(error, 'backoff_seconds')
    
    def test_resource_error_retry_parameters(self):
        """Test retry parameters for ResourceUnavailableError."""
        error = ResourceUnavailableError(
            agent_type="api_agent",
            task_id="api-001",
            resource_name="External API",
            reason="Rate limited",
        )
        
        # Should inherit default retry parameters
        assert error.max_retries == 3
        assert error.backoff_seconds == 1.0
        
        # Test with custom retry parameters
        error_custom = ResourceUnavailableError(
            agent_type="api_agent",
            task_id="api-002",
            resource_name="External API",
            reason="Rate limited",
        )
        error_custom.max_retries = 5
        error_custom.backoff_seconds = 10.0
        
        assert error_custom.max_retries == 5
        assert error_custom.backoff_seconds == 10.0


class TestTokenLimitExceededError:
    """Test the TokenLimitExceededError class."""
    
    def test_token_error_initialization(self):
        """Test TokenLimitExceededError initialization."""
        error = TokenLimitExceededError(
            agent_type="llm_agent",
            task_id="token-001",
            tokens_used=5000,
            limit=4000
        )
        
        assert error.agent_type == "llm_agent"
        assert error.task_id == "token-001"
        assert error.tokens_used == 5000
        assert error.limit == 4000
        assert "Token limit exceeded: 5000/4000" in str(error)
    
    def test_token_error_message_format(self):
        """Test the message format for token errors."""
        error = TokenLimitExceededError(
            agent_type="gpt_agent",
            task_id="gpt-123",
            tokens_used=10500,
            limit=8000
        )
        
        expected = "[gpt_agent] Task gpt-123: Token limit exceeded: 10500/8000"
        assert str(error) == expected
    
    def test_token_error_inheritance(self):
        """Test that TokenLimitExceededError inherits from AgentError."""
        error = TokenLimitExceededError("agent", "task", 100, 50)
        
        assert isinstance(error, Exception)
        assert isinstance(error, AgentError)
        assert isinstance(error, TokenLimitExceededError)
        assert not isinstance(error, RetryableError)
    
    def test_token_error_edge_cases(self):
        """Test edge cases for token limits."""
        # Exactly at limit
        error1 = TokenLimitExceededError("agent", "task1", 1000, 1000)
        assert error1.tokens_used == error1.limit
        
        # Zero tokens
        error2 = TokenLimitExceededError("agent", "task2", 0, 100)
        assert error2.tokens_used == 0
        
        # Large numbers
        error3 = TokenLimitExceededError("agent", "task3", 1_000_000, 500_000)
        assert error3.tokens_used == 1_000_000
        assert error3.limit == 500_000


class TestErrorHierarchy:
    """Test the overall error hierarchy and interactions."""
    
    def test_exception_hierarchy(self):
        """Test the complete exception hierarchy."""
        # Create instances of each error type
        base_error = AgentError("agent", "task", "message")
        retry_error = RetryableError("agent", "task", "message")
        timeout_error = TimeoutError("agent", "task", 30.0)
        validation_error = ValidationError("agent", "task", "field", "reason")
        resource_error = ResourceUnavailableError("agent", "task", "resource")
        token_error = TokenLimitExceededError("agent", "task", 100, 50)
        
        # Test inheritance relationships
        errors = [base_error, retry_error, timeout_error, 
                 validation_error, resource_error, token_error]
        
        for error in errors:
            assert isinstance(error, Exception)
            assert isinstance(error, AgentError)
        
        # Test RetryableError subclasses
        assert isinstance(retry_error, RetryableError)
        assert isinstance(resource_error, RetryableError)
        assert not isinstance(timeout_error, RetryableError)
        assert not isinstance(validation_error, RetryableError)
        assert not isinstance(token_error, RetryableError)
    
    def test_catching_errors_by_type(self):
        """Test catching errors at different hierarchy levels."""
        
        def raise_resource_error():
            raise ResourceUnavailableError("agent", "task", "db")
        
        # Should be caught as ResourceUnavailableError
        with pytest.raises(ResourceUnavailableError):
            raise_resource_error()
        
        # Should be caught as RetryableError
        with pytest.raises(RetryableError):
            raise_resource_error()
        
        # Should be caught as AgentError
        with pytest.raises(AgentError):
            raise_resource_error()
        
        # Should be caught as Exception
        with pytest.raises(Exception):
            raise_resource_error()
    
    def test_error_attributes_consistency(self):
        """Test that all errors have consistent base attributes."""
        errors = [
            AgentError("agent1", "task1", "msg1"),
            RetryableError("agent2", "task2", "msg2"),
            TimeoutError("agent3", "task3", 10.0),
            ValidationError("agent4", "task4", "field", "reason"),
            ResourceUnavailableError("agent5", "task5", "resource"),
            TokenLimitExceededError("agent6", "task6", 100, 50)
        ]
        
        for i, error in enumerate(errors, 1):
            assert hasattr(error, 'agent_type')
            assert hasattr(error, 'task_id')
            assert hasattr(error, 'timestamp')
            assert error.agent_type == f"agent{i}"
            assert error.task_id == f"task{i}"
            assert isinstance(error.timestamp, float)
    
    def test_error_retry_behavior(self):
        """Test retry behavior for retryable vs non-retryable errors."""
        retryable_errors = [
            RetryableError("agent", "task", "message"),
            ResourceUnavailableError("agent", "task", "resource")
        ]
        
        non_retryable_errors = [
            AgentError("agent", "task", "message"),
            TimeoutError("agent", "task", 10.0),
            ValidationError("agent", "task", "field", "reason"),
            TokenLimitExceededError("agent", "task", 100, 50)
        ]
        
        for error in retryable_errors:
            assert isinstance(error, RetryableError)
            assert hasattr(error, 'max_retries')
            assert hasattr(error, 'backoff_seconds')
            assert error.max_retries > 0
            assert error.backoff_seconds > 0
        
        for error in non_retryable_errors:
            assert not isinstance(error, RetryableError)
