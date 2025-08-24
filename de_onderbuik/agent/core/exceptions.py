"""
Comprehensive error handling framework for the agent system.

This module defines a hierarchy of exceptions used throughout the agent
and orchestrator components for consistent error handling and recovery.
"""

import time
from typing import Optional


class AgentError(Exception):
    """
    Base exception class for all agent-related errors.
    
    Attributes:
        agent_type: Type/name of the agent that raised the error
        task_id: Unique identifier of the task that caused the error
        timestamp: Unix timestamp when the error occurred
        message: Error message
    """
    
    def __init__(self, agent_type: str, task_id: str, message: str):
        """
        Initialize AgentError.
        
        Args:
            agent_type: Type/name of the agent raising the error
            task_id: Unique identifier of the task
            message: Descriptive error message
        """
        self.agent_type = agent_type
        self.task_id = task_id
        self.timestamp = time.time()
        super().__init__(message)
    
    def __str__(self) -> str:
        """String representation of the error."""
        return f"[{self.agent_type}] Task {self.task_id}: {super().__str__()}"


class RetryableError(AgentError):
    """
    Base class for errors that can be retried.
    
    Attributes:
        max_retries: Maximum number of retry attempts allowed
        backoff_seconds: Time to wait between retry attempts
    """
    
    max_retries: int = 3
    backoff_seconds: float = 1.0
    
    def __init__(self, agent_type: str, task_id: str, message: str,
                 max_retries: Optional[int] = None,
                 backoff_seconds: Optional[float] = None):
        """
        Initialize RetryableError.
        
        Args:
            agent_type: Type/name of the agent raising the error
            task_id: Unique identifier of the task
            message: Descriptive error message
            max_retries: Optional override for maximum retry attempts
            backoff_seconds: Optional override for backoff time
        """
        super().__init__(agent_type, task_id, message)
        if max_retries is not None:
            self.max_retries = max_retries
        if backoff_seconds is not None:
            self.backoff_seconds = backoff_seconds


class TimeoutError(AgentError):
    """
    Raised when an agent task exceeds its timeout limit.
    """
    
    def __init__(self, agent_type: str, task_id: str,
                 timeout_seconds: float):
        """
        Initialize TimeoutError.
        
        Args:
            agent_type: Type/name of the agent raising the error
            task_id: Unique identifier of the task
            timeout_seconds: The timeout limit that was exceeded
        """
        message = f"Task execution exceeded timeout of {timeout_seconds} seconds"
        super().__init__(agent_type, task_id, message)
        self.timeout_seconds = timeout_seconds


class ValidationError(AgentError):
    """
    Raised when input validation fails.
    """
    
    def __init__(self, agent_type: str, task_id: str,
                 field: str, reason: str):
        """
        Initialize ValidationError.
        
        Args:
            agent_type: Type/name of the agent raising the error
            task_id: Unique identifier of the task
            field: The field that failed validation
            reason: Reason for validation failure
        """
        message = f"Validation failed for field '{field}': {reason}"
        super().__init__(agent_type, task_id, message)
        self.field = field
        self.reason = reason


class ResourceUnavailableError(RetryableError):
    """
    Raised when a required resource is temporarily unavailable.
    
    This is a retryable error as the resource may become available later.
    """
    
    def __init__(self, agent_type: str, task_id: str,
                 resource_name: str, reason: Optional[str] = None):
        """
        Initialize ResourceUnavailableError.
        
        Args:
            agent_type: Type/name of the agent raising the error
            task_id: Unique identifier of the task
            resource_name: Name of the unavailable resource
            reason: Optional reason for unavailability
        """
        message = f"Resource '{resource_name}' is unavailable"
        if reason:
            message += f": {reason}"
        super().__init__(agent_type, task_id, message)
        self.resource_name = resource_name


class TokenLimitExceededError(AgentError):
    """
    Raised when token usage exceeds the specified limit.
    """
    
    def __init__(self, agent_type: str, task_id: str,
                 tokens_used: int, limit: int):
        """
        Initialize TokenLimitExceededError.
        
        Args:
            agent_type: Type/name of the agent raising the error
            task_id: Unique identifier of the task
            tokens_used: Number of tokens that were used
            limit: Maximum token limit that was exceeded
        """
        super().__init__(agent_type, task_id,
                        f"Token limit exceeded: {tokens_used}/{limit}")
        self.tokens_used = tokens_used
        self.limit = limit
