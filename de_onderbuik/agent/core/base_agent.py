"""
Abstract base classes for agents and orchestrators.

This module defines the foundational abstract classes that all agents
and orchestrators must implement, providing comprehensive error handling,
observability, and LangGraph integration.
"""

import asyncio
import time
import uuid
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Type

from de_onderbuik.agent.core.protocols import (
    AgentTask, 
    AgentResult, 
    TaskStatus, 
    BaseAgentState
)
from de_onderbuik.agent.core.exceptions import (
    TimeoutError, 
    TokenLimitExceededError,
    ValidationError,
    RetryableError
)
from de_onderbuik.agent.core.token_counter import TokenCounter


class BaseAgent(ABC):
    """
    Abstract base class for all agents in the system.
    
    Provides comprehensive error handling, timeout management, token counting,
    and observability metrics. All concrete agents must inherit from this class.
    """
    
    def __init__(self):
        """Initialize the base agent with metrics and utilities."""
        self.agent_id = f"{self.agent_type}_{uuid.uuid4().hex[:8]}"
        self._graph = None
        self.token_counter = TokenCounter()
        self._metrics = {
            'total_executions': 0,
            'successful_executions': 0,
            'failed_executions': 0,
            'total_tokens_used': 0,
            'average_execution_time_ms': 0.0
        }
    
    @property
    @abstractmethod
    def agent_type(self) -> str:
        """
        Return the type identifier for this agent.
        
        Returns:
            String identifier for the agent type
        """
        pass
    
    @property
    @abstractmethod
    def capabilities(self) -> List[str]:
        """
        Return the list of capabilities this agent supports.
        
        Returns:
            List of capability strings this agent can handle
        """
        pass
    
    @property
    @abstractmethod
    def max_context_tokens(self) -> int:
        """
        Return the maximum context tokens this agent can handle.
        
        Returns:
            Maximum number of tokens allowed in context
        """
        pass
    
    async def execute(self, task: AgentTask) -> AgentResult:
        """
        Execute task with timeout, retry logic, and token management.
        
        This method provides the main execution wrapper with comprehensive
        error handling, timeout management, and metrics tracking.
        
        Args:
            task: The task to execute
            
        Returns:
            AgentResult containing execution results and metadata
            
        Raises:
            TimeoutError: If task exceeds timeout limit
            TokenLimitExceededError: If input exceeds token limits
        """
        start_time = time.time()
        self._metrics['total_executions'] += 1
        
        # Validate task capability
        if not self.validate_task(task):
            self._metrics['failed_executions'] += 1
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Capability '{task.capability}' not supported by {self.agent_type}"
            )
        
        # Check token limits
        input_tokens = self.token_counter.count_tokens(task.payload)
        if input_tokens > self.max_context_tokens:
            raise TokenLimitExceededError(
                self.agent_type, task.task_id,
                input_tokens, self.max_context_tokens
            )
        
        try:
            # Execute with timeout
            result = await asyncio.wait_for(
                self._execute_internal(task),
                timeout=task.timeout_seconds
            )
            
            # Track metrics
            execution_time = (time.time() - start_time) * 1000
            result.execution_time_ms = execution_time
            self._update_metrics(result, execution_time)
            
            return result
            
        except asyncio.TimeoutError:
            self._metrics['failed_executions'] += 1
            raise TimeoutError(
                self.agent_type, task.task_id,
                task.timeout_seconds
            )
        except Exception as e:
            self._metrics['failed_executions'] += 1
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=str(e), error_type=type(e).__name__
            )
    
    @abstractmethod
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Internal execution logic to be implemented by subclasses.
        
        This method contains the actual agent-specific logic and must be
        implemented by all concrete agent classes.
        
        Args:
            task: The task to execute
            
        Returns:
            AgentResult containing execution results
        """
        pass
    
    def validate_task(self, task: AgentTask) -> bool:
        """
        Validate that this agent can handle the given task.
        
        Args:
            task: The task to validate
            
        Returns:
            True if task can be handled, False otherwise
        """
        return task.capability in self.capabilities
    
    def _create_result(self, task: AgentTask, status: TaskStatus,
                      result: Optional[Dict[str, Any]] = None,
                      error: Optional[str] = None,
                      error_type: Optional[str] = None) -> AgentResult:
        """
        Create an AgentResult with proper token counting and metadata.
        
        Args:
            task: The original task
            status: Execution status
            result: Optional result data
            error: Optional error message
            error_type: Optional error type
            
        Returns:
            Properly formatted AgentResult
        """
        tokens_used = self.token_counter.count_tokens(result) if result else 0
        return AgentResult(
            task_id=task.task_id,
            status=status,
            tokens_used=tokens_used,
            execution_time_ms=0.0,  # Will be set by execute()
            result=result,
            error=error,
            error_type=error_type,
            metadata={
                'agent_type': self.agent_type, 
                'agent_id': self.agent_id,
                'input_tokens': self.token_counter.count_tokens(task.payload)
            }
        )
    
    def _update_metrics(self, result: AgentResult, execution_time: float):
        """
        Update internal metrics based on execution result.
        
        Args:
            result: The execution result
            execution_time: Execution time in milliseconds
        """
        if result.status == TaskStatus.SUCCESS:
            self._metrics['successful_executions'] += 1
        else:
            self._metrics['failed_executions'] += 1
        
        self._metrics['total_tokens_used'] += result.tokens_used
        
        # Update rolling average execution time
        total_execs = self._metrics['total_executions']
        if total_execs > 0:
            prev_avg = self._metrics['average_execution_time_ms']
            self._metrics['average_execution_time_ms'] = (
                (prev_avg * (total_execs - 1) + execution_time) / total_execs
            )
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        Get a copy of current agent metrics.
        
        Returns:
            Dictionary containing current metrics
        """
        return self._metrics.copy()
    
    def reset_metrics(self):
        """Reset all metrics to initial values."""
        self._metrics = {
            'total_executions': 0,
            'successful_executions': 0,
            'failed_executions': 0,
            'total_tokens_used': 0,
            'average_execution_time_ms': 0.0
        }


class BaseOrchestratorAgent(BaseAgent):
    """
    Abstract base class for orchestrator agents that coordinate multiple sub-agents.
    
    Extends BaseAgent with workflow management capabilities and sub-agent coordination.
    """
    
    def __init__(self):
        """Initialize the orchestrator with sub-agent tracking."""
        super().__init__()
        self._sub_agents: Dict[str, BaseAgent] = {}
        self._workflow_metrics = {
            'total_workflows': 0,
            'successful_workflows': 0,
            'failed_workflows': 0,
            'average_sub_agents_per_workflow': 0.0
        }
    
    @property
    @abstractmethod
    def workflow_capabilities(self) -> List[str]:
        """
        Return the list of workflow capabilities this orchestrator supports.
        
        Returns:
            List of workflow capability strings
        """
        pass
    
    def register_sub_agent(self, capability: str, agent: BaseAgent):
        """
        Register a sub-agent for a specific capability.
        
        Args:
            capability: The capability this agent handles
            agent: The agent instance to register
        """
        self._sub_agents[capability] = agent
    
    def get_sub_agent(self, capability: str) -> Optional[BaseAgent]:
        """
        Get the sub-agent registered for a capability.
        
        Args:
            capability: The capability to look up
            
        Returns:
            The registered agent or None if not found
        """
        return self._sub_agents.get(capability)
    
    async def execute_workflow(self, tasks: List[AgentTask]) -> List[AgentResult]:
        """
        Execute a workflow consisting of multiple tasks.
        
        Args:
            tasks: List of tasks to execute in the workflow
            
        Returns:
            List of results from task execution
        """
        start_time = time.time()
        self._workflow_metrics['total_workflows'] += 1
        
        results = []
        errors = []
        
        try:
            for task in tasks:
                # Find appropriate sub-agent
                sub_agent = self.get_sub_agent(task.capability)
                if not sub_agent:
                    result = self._create_result(
                        task, TaskStatus.FAILURE,
                        error=f"No sub-agent available for capability: {task.capability}"
                    )
                    results.append(result)
                    errors.append(result.error)
                    continue
                
                # Execute task with sub-agent
                try:
                    result = await sub_agent.execute(task)
                    results.append(result)
                    
                    if result.status == TaskStatus.FAILURE:
                        errors.append(result.error)
                        
                except Exception as e:
                    error_result = self._create_result(
                        task, TaskStatus.FAILURE,
                        error=str(e), error_type=type(e).__name__
                    )
                    results.append(error_result)
                    errors.append(str(e))
            
            # Update workflow metrics
            execution_time = (time.time() - start_time) * 1000
            self._update_workflow_metrics(results, len(tasks), execution_time)
            
            return results
            
        except Exception as e:
            self._workflow_metrics['failed_workflows'] += 1
            # Create failure results for any remaining tasks
            for task in tasks[len(results):]:
                error_result = self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Workflow failed: {str(e)}"
                )
                results.append(error_result)
            
            return results
    
    def _update_workflow_metrics(self, results: List[AgentResult], 
                                task_count: int, execution_time: float):
        """
        Update workflow-specific metrics.
        
        Args:
            results: List of task results
            task_count: Number of tasks in workflow
            execution_time: Total workflow execution time
        """
        # Check if workflow was successful (all tasks succeeded)
        all_successful = all(r.status == TaskStatus.SUCCESS for r in results)
        
        if all_successful:
            self._workflow_metrics['successful_workflows'] += 1
        else:
            self._workflow_metrics['failed_workflows'] += 1
        
        # Update average sub-agents per workflow
        total_workflows = self._workflow_metrics['total_workflows']
        if total_workflows > 0:
            prev_avg = self._workflow_metrics['average_sub_agents_per_workflow']
            self._workflow_metrics['average_sub_agents_per_workflow'] = (
                (prev_avg * (total_workflows - 1) + task_count) / total_workflows
            )
    
    def get_workflow_metrics(self) -> Dict[str, Any]:
        """
        Get workflow-specific metrics.
        
        Returns:
            Dictionary containing workflow metrics
        """
        return self._workflow_metrics.copy()
    
    def get_all_metrics(self) -> Dict[str, Any]:
        """
        Get both agent and workflow metrics.
        
        Returns:
            Combined metrics dictionary
        """
        return {
            'agent_metrics': self.get_metrics(),
            'workflow_metrics': self.get_workflow_metrics(),
            'sub_agents': {
                capability: agent.get_metrics() 
                for capability, agent in self._sub_agents.items()
            }
        }
