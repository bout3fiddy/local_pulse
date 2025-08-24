"""
Core data structures and protocols for agent communication.

This module defines the foundational data structures used for communication
between agents and orchestrators in the Local Pulse system.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional, TypedDict
import time


class TaskStatus(Enum):
    """Status states for agent task execution."""
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"
    TIMEOUT = "timeout"
    RETRY = "retry"


class RequestType(Enum):
    """Types of requests that can be handled by the system."""
    IMAGE_PROCESSING = "image_processing"
    CONVERSATIONAL_QUERY = "conversational_query"
    ENRICHMENT_REQUEST = "enrichment_request"


@dataclass
class AgentTask:
    """
    Represents a task to be executed by an agent.
    
    Attributes:
        task_id: Unique identifier for the task
        capability: The specific capability required to execute this task
        payload: Task-specific data and parameters
        context_limit: Maximum number of context tokens allowed
        timeout_seconds: Maximum execution time before timeout
        retry_count: Current number of retry attempts
        max_retries: Maximum number of retry attempts allowed
    """
    task_id: str
    capability: str
    payload: Dict[str, Any]
    context_limit: int = 500
    timeout_seconds: float = 30.0
    retry_count: int = 0
    max_retries: int = 3


@dataclass
class AgentResult:
    """
    Represents the result of an agent task execution.
    
    Attributes:
        task_id: Unique identifier of the executed task
        status: Execution status
        tokens_used: Number of tokens consumed during execution
        execution_time_ms: Execution time in milliseconds
        result: Task execution result data
        error: Error message if execution failed
        error_type: Type/class of error that occurred
        metadata: Additional execution metadata
    """
    task_id: str
    status: TaskStatus
    tokens_used: int
    execution_time_ms: float
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    error_type: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class OrchestratorRequest:
    """
    Represents a request to the orchestrator from various sources.
    
    Attributes:
        request_id: Unique identifier for the request
        request_type: Type of request being made
        source: Origin of the request (whatsapp, api, cli)
        payload: Request-specific data
        user_context: Additional user context information
        timestamp: Unix timestamp of request creation
    """
    request_id: str
    request_type: RequestType
    source: str  # "whatsapp", "api", "cli"
    payload: Dict[str, Any]
    user_context: Optional[Dict[str, Any]] = None
    timestamp: Optional[float] = field(default_factory=lambda: time.time())


class BaseAgentState(TypedDict, total=False):
    """
    TypedDict defining the state structure for LangGraph agents.
    
    This defines the common state fields that all agents in the system
    will use for maintaining execution context and tracking.
    """
    # Core identification
    task_id: str
    agent_type: str
    
    # Task details
    capability: str
    payload: Dict[str, Any]
    
    # Execution tracking
    status: str  # String representation of TaskStatus
    tokens_used: int
    execution_time_ms: float
    
    # Results and errors
    result: Optional[Dict[str, Any]]
    error: Optional[str]
    error_type: Optional[str]
    
    # Context and limits
    context: Dict[str, Any]
    context_limit: int
    
    # Retry and timeout management
    retry_count: int
    max_retries: int
    timeout_at: float
    retry_attempts: int
    
    # Metadata
    metadata: Optional[Dict[str, Any]]
    created_at: float
    updated_at: float
