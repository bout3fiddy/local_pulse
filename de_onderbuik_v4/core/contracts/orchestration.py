"""
Orchestration Contracts - LangGraph Node and Agent Interfaces

Purpose:
    Defines contracts for orchestration components including agents and executors.
    Ensures consistent behavior and enables proper abstraction for LangGraph nodes.

Critical Components:
    - DecisionAgent: Contract for decision-making agents
    - ExecutionEngine: Contract for tool execution engines
    - OrchestrationResult: Standard result format
    - AgentMetadata: Standard metadata for agents

Navigation Guide:
    1. Start with DecisionAgent for routing/decision components
    2. See ExecutionEngine for tool execution components
    3. Check OrchestrationResult for standard responses
    4. Review AgentMetadata for agent information

Design Decisions:
    - ABC-based contracts following existing pattern (like QueryClassifier)
    - Standard result formats for state management
    - Health checking for monitoring
    - Metadata for observability

Dependencies:
    - Used by: CoreAgent, ToolExecutor, ConversationOrchestrator
    - Depends on: abc, typing
    - External: None (pure interface definitions)

Example Usage:
    class MyAgent(DecisionAgent):
        async def decide(self, state: AppState) -> DecisionResult:
            return DecisionResult(next_node="execute", updates={})

Performance Notes:
    - Interface overhead: negligible
    - Type checking: compile-time only
    - Runtime: no performance impact
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from .tools import ToolResult


class AgentType(Enum):
    """Agent type classification."""
    DECISION = "decision"
    EXECUTION = "execution"
    RESPONSE = "response"
    MEMORY = "memory"


class ExecutionStrategy(Enum):
    """Execution strategy types."""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    ADAPTIVE = "adaptive"


@dataclass
class AgentMetadata:
    """Standard metadata for orchestration agents."""
    agent_type: AgentType
    avg_latency_ms: int = 100
    supports_streaming: bool = False
    supports_parallel: bool = False
    requires_memory: bool = False
    confidence_threshold: float = 0.6
    version: str = "1.0.0"
    dependencies: List[str] = field(default_factory=list)


@dataclass
class DecisionResult:
    """Result from decision-making agents."""
    next_node: str
    state_updates: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    reasoning: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_tuple(self) -> Tuple[str, Dict[str, Any]]:
        """Convert to tuple format expected by orchestrator."""
        return self.next_node, self.state_updates


@dataclass
class ExecutionResult:
    """Result from execution engines."""
    success: bool
    results: List[ToolResult] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    processing_time_ms: int = 0
    parallel_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict format for state updates."""
        result = {
            "success": self.success,
            "processing_time_ms": self.processing_time_ms,
            "metadata": {
                **self.metadata,
                "parallel_count": self.parallel_count,
                "timestamp": datetime.now().isoformat()
            }
        }
        
        if self.results:
            # Convert ToolResults to dicts
            result["tool_results"] = [
                r.to_dict() if hasattr(r, 'to_dict') else r 
                for r in self.results
            ]
        
        if self.errors:
            result["errors"] = self.errors
            
        return result


class DecisionAgent(ABC):
    """
    Abstract contract for decision-making agents in orchestration.
    
    Decision agents analyze state and determine next actions,
    similar to QueryClassifier but for conversation flow.
    """
    
    metadata: AgentMetadata
    
    @abstractmethod
    async def decide(self, state: Dict[str, Any]) -> DecisionResult:
        """
        Make routing decision based on conversation state.
        
        @param state: Current conversation state
        @type state: Dict[str, Any]
        @return: Decision with next node and state updates
        @rtype: DecisionResult
        
        Note: This method should NEVER raise exceptions.
              Always return a valid decision result.
        """
        pass
    
    @abstractmethod
    def get_confidence_threshold(self) -> float:
        """
        Get the confidence threshold for this agent.
        
        @return: Minimum confidence for decisions
        @rtype: float
        """
        pass
    
    def is_healthy(self) -> bool:
        """
        Check if the agent is healthy and ready to make decisions.
        
        @return: True if agent is operational
        @rtype: bool
        """
        return True  # Default implementation


class ExecutionEngine(ABC):
    """
    Abstract contract for execution engines in orchestration.
    
    Execution engines handle tool execution with retry policies,
    similar to Worker but for orchestration tools.
    """
    
    metadata: AgentMetadata
    
    @abstractmethod
    async def execute(self, state: Dict[str, Any]) -> ExecutionResult:
        """
        Execute tools based on conversation state.
        
        @param state: Current conversation state with tool selection
        @type state: Dict[str, Any]
        @return: Execution result with tool outputs
        @rtype: ExecutionResult
        
        Note: This method should handle all errors gracefully.
              Failed executions should return ExecutionResult with success=False.
        """
        pass
    
    @abstractmethod
    async def execute_parallel(self, 
                              state: Dict[str, Any], 
                              entities: List[Dict]) -> ExecutionResult:
        """
        Execute multiple tools in parallel.
        
        @param state: Current conversation state
        @type state: Dict[str, Any]
        @param entities: List of entities to process
        @type entities: List[Dict]
        @return: Parallel execution result
        @rtype: ExecutionResult
        """
        pass
    
    @abstractmethod
    def get_execution_strategy(self) -> ExecutionStrategy:
        """
        Get the execution strategy used by this engine.
        
        @return: Execution strategy type
        @rtype: ExecutionStrategy
        """
        pass
    
    def is_healthy(self) -> bool:
        """
        Check if the execution engine is healthy.
        
        @return: True if engine is operational
        @rtype: bool
        """
        return True  # Default implementation


class MemoryAgent(ABC):
    """
    Abstract contract for memory management agents.
    
    Memory agents handle context building and memory operations,
    though with mem0 this becomes much simpler.
    """
    
    @abstractmethod
    async def build_context(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build context for conversation processing.
        
        @param state: Current conversation state
        @type state: Dict[str, Any]
        @return: Context dictionary
        @rtype: Dict[str, Any]
        """
        pass
    
    @abstractmethod
    async def update_memory(self, state: Dict[str, Any]) -> None:
        """
        Update memory with conversation results.
        
        @param state: Conversation state with results
        @type state: Dict[str, Any]
        """
        pass


# Helper functions for contract validation
def validate_decision_agent(agent: Any) -> bool:
    """
    Validate that an agent implements DecisionAgent contract.
    
    @param agent: Agent instance to validate
    @type agent: Any
    @return: True if agent is contract-compliant
    @rtype: bool
    """
    return isinstance(agent, DecisionAgent)


def validate_execution_engine(engine: Any) -> bool:
    """
    Validate that an engine implements ExecutionEngine contract.
    
    @param engine: Engine instance to validate
    @type engine: Any
    @return: True if engine is contract-compliant
    @rtype: bool
    """
    return isinstance(engine, ExecutionEngine)


def create_agent_metadata(
    agent_type: AgentType,
    avg_latency_ms: int = 100,
    confidence_threshold: float = 0.6,
    **kwargs
) -> AgentMetadata:
    """
    Create standardized agent metadata.
    
    @param agent_type: Type of agent
    @type agent_type: AgentType
    @param avg_latency_ms: Average processing time
    @type avg_latency_ms: int
    @param confidence_threshold: Decision confidence threshold
    @type confidence_threshold: float
    @return: Agent metadata instance
    @rtype: AgentMetadata
    """
    return AgentMetadata(
        agent_type=agent_type,
        avg_latency_ms=avg_latency_ms,
        confidence_threshold=confidence_threshold,
        **kwargs
    )
