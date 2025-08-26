"""
Advanced workflow management system with state persistence and error recovery.

This module provides sophisticated workflow state management, execution tracking,
error recovery mechanisms, and workflow template management for the MasterOrchestrator.

Key Features:
- Persistent workflow state with cache-based storage
- Step-by-step execution tracking with detailed metadata
- Error recovery and retry mechanisms with exponential backoff
- Workflow template system for extensible patterns
- Performance monitoring and execution analytics
- Circuit breaker integration for reliability
"""

import asyncio
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import time
import uuid
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Union, Callable

from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.agent.core.exceptions import (
    AgentError,
    ValidationError,
    TimeoutError,
    ResourceUnavailableError,
    RetryableError
)
from de_onderbuik.agent.core.registry import AgentRegistry
from de_onderbuik.utils.cache_manager import CacheManager

logger = get_logger(__name__)


class WorkflowStatus(Enum):
    """Workflow execution status states."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"
    RECOVERING = "recovering"


class StepStatus(Enum):
    """Individual step execution status states."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    RETRYING = "retrying"


class StepType(Enum):
    """Types of workflow steps."""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    CONDITIONAL = "conditional"
    RECOVERY = "recovery"


@dataclass
class WorkflowStep:
    """
    Represents a single step in a workflow execution.
    
    Provides comprehensive step tracking with execution metadata,
    error handling, and performance monitoring.
    """
    step_id: str
    step_name: str
    agent_capability: str
    step_type: StepType = StepType.SEQUENTIAL
    status: StepStatus = StepStatus.PENDING
    
    # Execution configuration
    payload: Dict[str, Any] = field(default_factory=dict)
    timeout_seconds: float = 30.0
    max_retries: int = 3
    retry_delay_seconds: float = 1.0
    
    # Execution tracking
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    execution_time_ms: float = 0.0
    retry_count: int = 0
    
    # Results and errors
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    error_type: Optional[str] = None
    agent_id: Optional[str] = None
    tokens_used: int = 0
    
    # Dependencies and conditions
    depends_on: List[str] = field(default_factory=list)
    condition: Optional[str] = None  # For conditional steps
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert step to dictionary for serialization."""
        return {
            'step_id': self.step_id,
            'step_name': self.step_name,
            'agent_capability': self.agent_capability,
            'step_type': self.step_type.value,
            'status': self.status.value,
            'payload': self.payload,
            'timeout_seconds': self.timeout_seconds,
            'max_retries': self.max_retries,
            'retry_delay_seconds': self.retry_delay_seconds,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'execution_time_ms': self.execution_time_ms,
            'retry_count': self.retry_count,
            'result': self.result,
            'error': self.error,
            'error_type': self.error_type,
            'agent_id': self.agent_id,
            'tokens_used': self.tokens_used,
            'depends_on': self.depends_on,
            'condition': self.condition,
            'metadata': self.metadata,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowStep':
        """Create step from dictionary data."""
        step = cls(
            step_id=data['step_id'],
            step_name=data['step_name'],
            agent_capability=data['agent_capability'],
            step_type=StepType(data.get('step_type', 'sequential')),
            status=StepStatus(data.get('status', 'pending')),
            payload=data.get('payload', {}),
            timeout_seconds=data.get('timeout_seconds', 30.0),
            max_retries=data.get('max_retries', 3),
            retry_delay_seconds=data.get('retry_delay_seconds', 1.0),
            execution_time_ms=data.get('execution_time_ms', 0.0),
            retry_count=data.get('retry_count', 0),
            result=data.get('result'),
            error=data.get('error'),
            error_type=data.get('error_type'),
            agent_id=data.get('agent_id'),
            tokens_used=data.get('tokens_used', 0),
            depends_on=data.get('depends_on', []),
            condition=data.get('condition'),
            metadata=data.get('metadata', {})
        )
        
        # Parse timestamps
        if data.get('start_time'):
            step.start_time = datetime.fromisoformat(data['start_time'])
        if data.get('end_time'):
            step.end_time = datetime.fromisoformat(data['end_time'])
        if data.get('created_at'):
            step.created_at = datetime.fromisoformat(data['created_at'])
        if data.get('updated_at'):
            step.updated_at = datetime.fromisoformat(data['updated_at'])
        
        return step


@dataclass
class WorkflowState:
    """
    Comprehensive workflow state with persistent storage capabilities.
    
    Manages complete workflow lifecycle including step tracking,
    error recovery, performance monitoring, and state persistence.
    """
    workflow_id: str
    workflow_name: str
    workflow_type: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    
    # Execution tracking
    steps: List[WorkflowStep] = field(default_factory=list)
    current_step_index: int = 0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    total_execution_time_ms: float = 0.0
    
    # Error handling and recovery
    error_count: int = 0
    recovery_attempts: int = 0
    last_error: Optional[str] = None
    last_error_time: Optional[datetime] = None
    
    # Resource tracking
    total_tokens_used: int = 0
    agents_involved: List[str] = field(default_factory=list)
    
    # Configuration
    max_recovery_attempts: int = 3
    enable_parallel_execution: bool = False
    
    # Metadata and context
    context: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert workflow state to dictionary for persistence."""
        return {
            'workflow_id': self.workflow_id,
            'workflow_name': self.workflow_name,
            'workflow_type': self.workflow_type,
            'status': self.status.value,
            'steps': [step.to_dict() for step in self.steps],
            'current_step_index': self.current_step_index,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'total_execution_time_ms': self.total_execution_time_ms,
            'error_count': self.error_count,
            'recovery_attempts': self.recovery_attempts,
            'last_error': self.last_error,
            'last_error_time': self.last_error_time.isoformat() if self.last_error_time else None,
            'total_tokens_used': self.total_tokens_used,
            'agents_involved': self.agents_involved,
            'max_recovery_attempts': self.max_recovery_attempts,
            'enable_parallel_execution': self.enable_parallel_execution,
            'context': self.context,
            'metadata': self.metadata,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WorkflowState':
        """Create workflow state from persisted dictionary data."""
        workflow = cls(
            workflow_id=data['workflow_id'],
            workflow_name=data['workflow_name'],
            workflow_type=data['workflow_type'],
            status=WorkflowStatus(data.get('status', 'pending')),
            current_step_index=data.get('current_step_index', 0),
            total_execution_time_ms=data.get('total_execution_time_ms', 0.0),
            error_count=data.get('error_count', 0),
            recovery_attempts=data.get('recovery_attempts', 0),
            last_error=data.get('last_error'),
            total_tokens_used=data.get('total_tokens_used', 0),
            agents_involved=data.get('agents_involved', []),
            max_recovery_attempts=data.get('max_recovery_attempts', 3),
            enable_parallel_execution=data.get('enable_parallel_execution', False),
            context=data.get('context', {}),
            metadata=data.get('metadata', {})
        )
        
        # Parse steps
        if 'steps' in data:
            workflow.steps = [WorkflowStep.from_dict(step_data) for step_data in data['steps']]
        
        # Parse timestamps
        if data.get('start_time'):
            workflow.start_time = datetime.fromisoformat(data['start_time'])
        if data.get('end_time'):
            workflow.end_time = datetime.fromisoformat(data['end_time'])
        if data.get('last_error_time'):
            workflow.last_error_time = datetime.fromisoformat(data['last_error_time'])
        if data.get('created_at'):
            workflow.created_at = datetime.fromisoformat(data['created_at'])
        if data.get('updated_at'):
            workflow.updated_at = datetime.fromisoformat(data['updated_at'])
        
        return workflow
    
    def get_current_step(self) -> Optional[WorkflowStep]:
        """Get the current step being executed."""
        if 0 <= self.current_step_index < len(self.steps):
            return self.steps[self.current_step_index]
        return None
    
    def get_completed_steps(self) -> List[WorkflowStep]:
        """Get all completed steps."""
        return [step for step in self.steps if step.status == StepStatus.COMPLETED]
    
    def get_failed_steps(self) -> List[WorkflowStep]:
        """Get all failed steps."""
        return [step for step in self.steps if step.status == StepStatus.FAILED]
    
    def get_pending_steps(self) -> List[WorkflowStep]:
        """Get all pending steps."""
        return [step for step in self.steps if step.status == StepStatus.PENDING]
    
    def is_complete(self) -> bool:
        """Check if workflow is complete."""
        return self.status in [WorkflowStatus.COMPLETED, WorkflowStatus.FAILED, WorkflowStatus.CANCELLED]
    
    def calculate_progress(self) -> float:
        """Calculate workflow progress percentage."""
        if not self.steps:
            return 0.0
        
        completed = len(self.get_completed_steps())
        return (completed / len(self.steps)) * 100.0


@dataclass
class WorkflowTemplate:
    """
    Template for creating standardized workflows.
    
    Provides reusable workflow patterns with configurable steps,
    error handling strategies, and execution parameters.
    """
    template_id: str
    template_name: str
    description: str
    workflow_type: str
    
    # Step definitions
    step_definitions: List[Dict[str, Any]] = field(default_factory=list)
    
    # Configuration
    default_timeout: float = 30.0
    max_retries: int = 3
    enable_parallel_execution: bool = False
    recovery_strategy: str = "exponential_backoff"
    
    # Metadata
    version: str = "1.0.0"
    created_by: str = "system"
    tags: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    
    def create_workflow(self, workflow_id: str, context: Dict[str, Any] = None) -> WorkflowState:
        """
        Create a workflow instance from this template.
        
        Args:
            workflow_id: Unique identifier for the workflow
            context: Additional context for workflow execution
            
        Returns:
            WorkflowState configured according to template
        """
        workflow = WorkflowState(
            workflow_id=workflow_id,
            workflow_name=self.template_name,
            workflow_type=self.workflow_type,
            enable_parallel_execution=self.enable_parallel_execution,
            context=context or {}
        )
        
        # Create steps from template definitions
        for i, step_def in enumerate(self.step_definitions):
            # Map template dependencies to actual workflow step IDs
            template_depends_on = step_def.get('depends_on', [])
            actual_depends_on = []
            for dep in template_depends_on:
                if dep.startswith('wf_step_'):
                    # Convert wf_step_0 -> {workflow_id}_step_0
                    step_index = dep.split('_')[-1]
                    actual_dep_id = f"{workflow_id}_step_{step_index}"
                    actual_depends_on.append(actual_dep_id)
                else:
                    # Keep as-is for custom dependencies
                    actual_depends_on.append(dep)
            
            step = WorkflowStep(
                step_id=f"{workflow_id}_step_{i}",
                step_name=step_def.get('name', f'Step {i+1}'),
                agent_capability=step_def['agent_capability'],
                step_type=StepType(step_def.get('step_type', 'sequential')),
                payload=step_def.get('payload', {}),
                timeout_seconds=step_def.get('timeout', self.default_timeout),
                max_retries=step_def.get('max_retries', self.max_retries),
                depends_on=actual_depends_on,
                condition=step_def.get('condition'),
                metadata={
                    'template_id': self.template_id,
                    'step_index': i,
                    **step_def.get('metadata', {})
                }
            )
            workflow.steps.append(step)
        
        return workflow


class WorkflowManager:
    """
    Advanced workflow management system with state persistence and error recovery.
    
    Provides comprehensive workflow lifecycle management including:
    - Persistent state storage and recovery
    - Step-by-step execution with error handling
    - Retry mechanisms with exponential backoff
    - Template-based workflow creation
    - Performance monitoring and analytics
    """
    
    def __init__(self, registry: AgentRegistry, cache_manager: Optional[CacheManager] = None):
        """
        Initialize the workflow manager.
        
        Args:
            registry: Agent registry for capability resolution
            cache_manager: Optional cache manager for state persistence
        """
        self.registry = registry
        self.cache_manager = cache_manager
        
        # Active workflows in memory
        self._active_workflows: Dict[str, WorkflowState] = {}
        
        # Template registry
        self._templates: Dict[str, WorkflowTemplate] = {}
        
        # Execution control
        self._execution_lock = asyncio.Lock()
        self._shutdown_requested = False
        
        # Performance metrics
        self._metrics = {
            'workflows_created': 0,
            'workflows_completed': 0,
            'workflows_failed': 0,
            'steps_executed': 0,
            'total_execution_time_ms': 0.0,
            'average_workflow_time_ms': 0.0,
            'error_recovery_success_rate': 0.0,
            'template_usage': {},
            'agent_utilization': {}
        }
        
        # Error tracking for circuit breaker
        self._consecutive_workflow_failures = 0
        self._circuit_breaker_threshold = 5
        self._workflow_circuit_open = False
        self._circuit_reset_time = None
        
        # Initialize default templates
        self._initialize_default_templates()
        
        logger.info(f"WorkflowManager initialized with {len(self._templates)} templates")
    
    async def create_workflow_from_template(self, 
                                          template_id: str,
                                          workflow_id: Optional[str] = None,
                                          context: Optional[Dict[str, Any]] = None) -> WorkflowState:
        """
        Create a new workflow from a registered template.
        
        Args:
            template_id: ID of the template to use
            workflow_id: Optional custom workflow ID
            context: Context data for workflow execution
            
        Returns:
            WorkflowState ready for execution
            
        Raises:
            ValidationError: If template not found or invalid
        """
        if template_id not in self._templates:
            raise ValidationError(
                'workflow_manager', 'template_creation',
                'template_id', f"Template not found: {template_id}"
            )
        
        template = self._templates[template_id]
        workflow_id = workflow_id or f"wf_{template_id}_{uuid.uuid4().hex[:8]}"
        
        # Create workflow from template
        workflow = template.create_workflow(workflow_id, context)
        
        # Register as active workflow
        self._active_workflows[workflow_id] = workflow
        
        # Update metrics
        self._metrics['workflows_created'] += 1
        if template_id in self._metrics['template_usage']:
            self._metrics['template_usage'][template_id] += 1
        else:
            self._metrics['template_usage'][template_id] = 1
        
        # Persist initial state
        await self._persist_workflow_state(workflow)
        
        logger.info(f"Created workflow {workflow_id} from template {template_id}")
        
        return workflow
    
    async def execute_workflow(self, workflow_id: str) -> WorkflowState:
        """
        Execute a workflow with comprehensive error handling and recovery.
        
        Args:
            workflow_id: ID of the workflow to execute
            
        Returns:
            Final workflow state after execution
            
        Raises:
            ValidationError: If workflow not found
            ResourceUnavailableError: If system resources unavailable
        """
        # Check circuit breaker
        if self._workflow_circuit_open:
            if self._should_reset_workflow_circuit():
                self._reset_workflow_circuit()
            else:
                raise ResourceUnavailableError(
                    'workflow_manager', workflow_id,
                    'workflow_execution', 'Workflow circuit breaker is open'
                )
        
        workflow = await self._get_workflow(workflow_id)
        if not workflow:
            raise ValidationError(
                'workflow_manager', workflow_id,
                'workflow_id', f"Workflow not found: {workflow_id}"
            )
        
        logger.info(f"Starting execution of workflow {workflow_id} ({workflow.workflow_type})")
        
        async with self._execution_lock:
            try:
                # Mark workflow as running
                workflow.status = WorkflowStatus.RUNNING
                workflow.start_time = datetime.now()
                await self._persist_workflow_state(workflow)
                
                # Execute workflow steps
                if workflow.enable_parallel_execution:
                    await self._execute_parallel_workflow(workflow)
                else:
                    await self._execute_sequential_workflow(workflow)
                
                # Mark as completed if successful
                if workflow.status == WorkflowStatus.RUNNING:
                    workflow.status = WorkflowStatus.COMPLETED
                    workflow.end_time = datetime.now()
                    workflow.total_execution_time_ms = (
                        (workflow.end_time - workflow.start_time).total_seconds() * 1000
                    )
                
                # Update success metrics
                self._metrics['workflows_completed'] += 1
                self._update_workflow_metrics(workflow)
                self._consecutive_workflow_failures = 0
                
                logger.info(f"Workflow {workflow_id} completed successfully")
                
            except Exception as e:
                # Handle workflow failure
                workflow.status = WorkflowStatus.FAILED
                workflow.end_time = datetime.now()
                workflow.last_error = str(e)
                workflow.last_error_time = datetime.now()
                workflow.error_count += 1
                
                # Update failure metrics
                self._metrics['workflows_failed'] += 1
                self._consecutive_workflow_failures += 1
                
                if self._consecutive_workflow_failures >= self._circuit_breaker_threshold:
                    self._open_workflow_circuit()
                
                logger.error(f"Workflow {workflow_id} failed with error: {str(e)} [workflow_execution_error]")
                
                # Attempt recovery if configured and error is recoverable
                should_attempt_recovery = (
                    workflow.recovery_attempts < workflow.max_recovery_attempts and
                    self._is_recoverable_error(e) and
                    not self._workflow_circuit_open
                )
                
                if should_attempt_recovery:
                    logger.info(f"Attempting recovery for workflow {workflow_id} (attempt {workflow.recovery_attempts + 1}/{workflow.max_recovery_attempts})")
                    await self._attempt_workflow_recovery(workflow, e)
                else:
                    if workflow.recovery_attempts >= workflow.max_recovery_attempts:
                        logger.error(f"Workflow {workflow_id} exhausted recovery attempts ({workflow.recovery_attempts}/{workflow.max_recovery_attempts})")
                    elif self._workflow_circuit_open:
                        logger.error(f"Workflow {workflow_id} recovery skipped due to circuit breaker")
                    elif not self._is_recoverable_error(e):
                        logger.error(f"Workflow {workflow_id} error is not recoverable: {type(e).__name__}")
                    
                    # Ensure workflow stays failed
                    workflow.status = WorkflowStatus.FAILED
                
            finally:
                # Always persist final state
                await self._persist_workflow_state(workflow)
        
        return workflow
    
    async def _execute_sequential_workflow(self, workflow: WorkflowState) -> None:
        """Execute workflow steps sequentially with error handling."""
        for i, step in enumerate(workflow.steps):
            workflow.current_step_index = i
            
            # Skip if already completed (e.g., from duplicate handling)
            if step.status == StepStatus.COMPLETED:
                logger.debug(f"Step {step.step_id} already completed, skipping")
                continue
            
            # Check dependencies
            if not await self._check_step_dependencies(step, workflow):
                step.status = StepStatus.SKIPPED
                continue
            
            # Check condition
            if step.condition and not await self._evaluate_step_condition(step, workflow):
                step.status = StepStatus.SKIPPED
                continue
            
            # Execute step with retry logic
            await self._execute_step_with_retry(step, workflow)
            
            # Persist state after each step
            await self._persist_workflow_state(workflow)
            
            # Check if step failed and workflow should stop
            if step.status == StepStatus.FAILED and not self._should_continue_after_failure(step, workflow):
                workflow.status = WorkflowStatus.FAILED
                break
    
    async def _execute_parallel_workflow(self, workflow: WorkflowState) -> None:
        """Execute workflow steps in parallel where possible."""
        # Group steps by dependencies
        step_groups = self._group_steps_by_dependencies(workflow.steps)
        
        for group in step_groups:
            # Execute all steps in group concurrently
            tasks = []
            for step in group:
                # Skip if already completed
                if step.status == StepStatus.COMPLETED:
                    logger.debug(f"Step {step.step_id} already completed, skipping")
                    continue
                    
                if await self._check_step_dependencies(step, workflow):
                    if not step.condition or await self._evaluate_step_condition(step, workflow):
                        task = self._execute_step_with_retry(step, workflow)
                        tasks.append(task)
                    else:
                        step.status = StepStatus.SKIPPED
                else:
                    step.status = StepStatus.SKIPPED
            
            # Wait for all steps in group to complete
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            
            # Persist state after each group
            await self._persist_workflow_state(workflow)
            
            # Check if any critical step failed
            group_failures = [step for step in group if step.status == StepStatus.FAILED]
            if group_failures and not self._should_continue_after_group_failure(group_failures, workflow):
                workflow.status = WorkflowStatus.FAILED
                break
    
    async def _execute_step_with_retry(self, step: WorkflowStep, workflow: WorkflowState) -> None:
        """Execute a single step with retry logic and error handling."""
        # Check if step is already completed (e.g., from duplicate handling)
        if step.status == StepStatus.COMPLETED:
            logger.debug(f"Step {step.step_id} already completed, skipping execution")
            return
        
        step.status = StepStatus.RUNNING
        step.start_time = datetime.now()
        
        for attempt in range(step.max_retries + 1):
            step.retry_count = attempt
            
            try:
                # Get agent for capability
                agent = self.registry.get_best_agent_for_capability(step.agent_capability)
                if not agent:
                    raise ResourceUnavailableError(
                        'workflow_manager', step.step_id,
                        step.agent_capability, 'No agent available for capability'
                    )
                
                # Create and execute task
                task = AgentTask(
                    task_id=step.step_id,
                    capability=step.agent_capability,
                    payload=step.payload,
                    timeout_seconds=step.timeout_seconds
                )
                

                
                # Execute with timeout
                result = await asyncio.wait_for(
                    agent.execute(task),
                    timeout=step.timeout_seconds
                )
                
                # Handle successful execution
                step.status = StepStatus.COMPLETED
                step.result = result.result
                step.tokens_used = result.tokens_used
                step.agent_id = getattr(agent, 'agent_id', None)
                step.error = None
                step.error_type = None
                
                # Debug: log step result info
                logger.debug(f"Step {step.step_id} completed with result: {step.result is not None}, type: {type(step.result)}")
                if step.result and isinstance(step.result, dict):
                    logger.debug(f"Step {step.step_id} result keys: {list(step.result.keys())}")
                
                # Track agent utilization
                agent_type = agent.agent_type
                if agent_type in self._metrics['agent_utilization']:
                    self._metrics['agent_utilization'][agent_type] += 1
                else:
                    self._metrics['agent_utilization'][agent_type] = 1
                
                # Update workflow totals
                workflow.total_tokens_used += result.tokens_used
                if step.agent_id and step.agent_id not in workflow.agents_involved:
                    workflow.agents_involved.append(step.agent_id)
                
                # Update dependent step payloads with this step's result
                await self._update_dependent_step_payloads(step, workflow)
                
                break  # Success - exit retry loop
                
            except asyncio.TimeoutError:
                step.error = f"Step timed out after {step.timeout_seconds} seconds"
                step.error_type = "TimeoutError"
                
            except AgentError as e:
                step.error = str(e)
                step.error_type = type(e).__name__
                
            except Exception as e:
                step.error = f"Unexpected error: {type(e).__name__}"
                step.error_type = type(e).__name__
            
            # If this was the last attempt, mark as failed
            if attempt == step.max_retries:
                step.status = StepStatus.FAILED
                workflow.error_count += 1
                logger.error(f"Step {step.step_id} failed after {attempt + 1} attempts")
                break
            
            # Wait before retry with exponential backoff
            if attempt < step.max_retries:
                step.status = StepStatus.RETRYING
                delay = step.retry_delay_seconds * (2 ** attempt)
                logger.warning(f"Step {step.step_id} failed (attempt {attempt + 1}), retrying in {delay}s")
                await asyncio.sleep(delay)
        
        # Update step timing
        step.end_time = datetime.now()
        if step.start_time:
            step.execution_time_ms = (step.end_time - step.start_time).total_seconds() * 1000
            step.updated_at = step.end_time
        
        # Update metrics
        self._metrics['steps_executed'] += 1
        self._metrics['total_execution_time_ms'] += step.execution_time_ms
    
    async def _check_step_dependencies(self, step: WorkflowStep, workflow: WorkflowState) -> bool:
        """Check if step dependencies are satisfied."""
        if not step.depends_on:
            return True
        
        for dep_step_id in step.depends_on:
            dep_step = next((s for s in workflow.steps if s.step_id == dep_step_id), None)
            if not dep_step or dep_step.status != StepStatus.COMPLETED:
                return False
        
        return True
    
    async def _evaluate_step_condition(self, step: WorkflowStep, workflow: WorkflowState) -> bool:
        """Evaluate step condition for conditional execution."""
        if not step.condition:
            return True
        
        # Simple condition evaluation - can be expanded
        try:
            # Basic condition evaluation based on workflow context
            context = {
                'workflow': workflow.context,
                'metadata': step.metadata,
                'previous_steps': {
                    s.step_id: s.result for s in workflow.steps 
                    if s.status == StepStatus.COMPLETED
                }
            }
            
            # For now, just check if condition key exists in context
            # This can be expanded to support more complex conditions
            return step.condition in str(context)
            
        except Exception as e:
            logger.warning(f"Failed to evaluate condition '{step.condition}' for step {step.step_id}: {e}")
            return True  # Default to true on evaluation failure
    
    def _should_continue_after_failure(self, failed_step: WorkflowStep, workflow: WorkflowState) -> bool:
        """Determine if workflow should continue after step failure."""
        # Check if step is marked as critical
        is_critical = failed_step.metadata.get('critical', True)
        
        # Check if workflow allows partial failures
        allow_partial_failure = workflow.metadata.get('allow_partial_failure', False)
        
        return allow_partial_failure and not is_critical
    
    def _should_continue_after_group_failure(self, failed_steps: List[WorkflowStep], workflow: WorkflowState) -> bool:
        """Determine if workflow should continue after parallel group failure."""
        # Check if any failed step is critical
        critical_failures = [step for step in failed_steps if step.metadata.get('critical', True)]
        
        # Continue if no critical failures and partial failure is allowed
        allow_partial_failure = workflow.metadata.get('allow_partial_failure', False)
        return allow_partial_failure and not critical_failures
    
    def _group_steps_by_dependencies(self, steps: List[WorkflowStep]) -> List[List[WorkflowStep]]:
        """Group steps for parallel execution based on dependencies."""
        # Simple dependency-based grouping
        groups = []
        remaining_steps = steps.copy()
        
        while remaining_steps:
            # Find steps with no unfulfilled dependencies
            ready_steps = []
            completed_step_ids = {step.step_id for group in groups for step in group}
            
            for step in remaining_steps:
                if not step.depends_on or all(dep_id in completed_step_ids for dep_id in step.depends_on):
                    ready_steps.append(step)
            
            if not ready_steps:
                # Circular dependency or other issue
                logger.error("Cannot resolve step dependencies - adding remaining steps as final group")
                ready_steps = remaining_steps.copy()
            
            groups.append(ready_steps)
            for step in ready_steps:
                remaining_steps.remove(step)
        
        return groups
    
    async def _attempt_workflow_recovery(self, workflow: WorkflowState, error: Exception) -> None:
        """
        Attempt to recover a failed workflow.
        
        Args:
            workflow: The failed workflow to recover
            error: The original error that caused the failure
        """
        original_status = workflow.status
        workflow.status = WorkflowStatus.RECOVERING
        workflow.recovery_attempts += 1
        
        logger.info(f"Starting recovery for workflow {workflow.workflow_id} (attempt {workflow.recovery_attempts}/{workflow.max_recovery_attempts})")
        logger.debug(f"Original error: {type(error).__name__}: {str(error)}")
        
        try:
            # Get failed steps that can be retried
            failed_steps = workflow.get_failed_steps()
            recoverable_steps = [
                step for step in failed_steps 
                if step.retry_count < step.max_retries
            ]
            
            if not recoverable_steps:
                logger.warning(f"No recoverable steps found for workflow {workflow.workflow_id}")
                workflow.status = WorkflowStatus.FAILED
                return
            
            logger.info(f"Resetting {len(recoverable_steps)} failed steps for recovery")
            
            # Reset recoverable steps
            for step in recoverable_steps:
                logger.debug(f"Resetting step {step.step_id} (retry {step.retry_count}/{step.max_retries})")
                step.status = StepStatus.PENDING
                step.error = None
                step.error_type = None
                # Don't reset retry_count - let individual step retry logic handle it
            
            # Reset workflow status to running for retry
            workflow.status = WorkflowStatus.RUNNING
            
            # Try executing again
            if workflow.enable_parallel_execution:
                await self._execute_parallel_workflow(workflow)
            else:
                await self._execute_sequential_workflow(workflow)
            
            # Check final status after recovery attempt
            if workflow.status == WorkflowStatus.RUNNING:
                workflow.status = WorkflowStatus.COMPLETED
                logger.info(f"Successfully recovered workflow {workflow.workflow_id}")
            elif workflow.status == WorkflowStatus.FAILED:
                logger.warning(f"Recovery attempt failed for workflow {workflow.workflow_id}")
            
        except Exception as recovery_error:
            # Recovery itself failed
            workflow.status = WorkflowStatus.FAILED
            workflow.last_error = f"Recovery attempt {workflow.recovery_attempts} failed: {str(recovery_error)}"
            logger.error(f"Recovery attempt failed for workflow {workflow.workflow_id}: {type(recovery_error).__name__}: {str(recovery_error)}")
            
            # If this was the last recovery attempt, log final failure
            if workflow.recovery_attempts >= workflow.max_recovery_attempts:
                logger.error(f"Workflow {workflow.workflow_id} permanently failed after {workflow.recovery_attempts} recovery attempts")
    
    async def _get_workflow(self, workflow_id: str) -> Optional[WorkflowState]:
        """Get workflow state from memory or persistent storage."""
        # Check active workflows first
        if workflow_id in self._active_workflows:
            return self._active_workflows[workflow_id]
        
        # Try loading from cache
        if self.cache_manager:
            try:
                cached_data = self.cache_manager.get(f"workflow_{workflow_id}")
                if cached_data:
                    workflow = WorkflowState.from_dict(cached_data)
                    self._active_workflows[workflow_id] = workflow
                    return workflow
            except Exception as e:
                logger.warning(f"Failed to load workflow {workflow_id} from cache: {e}")
        
        return None
    
    async def _persist_workflow_state(self, workflow: WorkflowState) -> None:
        """Persist workflow state to cache storage."""
        if not self.cache_manager:
            return
        
        try:
            workflow.updated_at = datetime.now()
            # Create a minimal payload for caching to avoid Firestore size limits
            workflow_dict = {
                'workflow_id': workflow.workflow_id,
                'workflow_name': workflow.workflow_name,
                'workflow_type': workflow.workflow_type,
                'status': workflow.status.value,
                'current_step_index': workflow.current_step_index,
                'start_time': workflow.start_time.isoformat() if workflow.start_time else None,
                'end_time': workflow.end_time.isoformat() if workflow.end_time else None,
                'total_execution_time_ms': workflow.total_execution_time_ms,
                'error_count': workflow.error_count,
                'recovery_attempts': workflow.recovery_attempts,
                'last_error': workflow.last_error,
                'total_tokens_used': workflow.total_tokens_used,
                'agents_involved': workflow.agents_involved,
                'created_at': workflow.created_at.isoformat(),
                'updated_at': workflow.updated_at.isoformat(),
                '_large_data_excluded': True  # Flag to indicate we've excluded large data
            }
            
            self.cache_manager.set(
                f"workflow_{workflow.workflow_id}",
                workflow_dict,
                metadata={"workflow_persistence": True, "minimal_payload": True}
            )
        except Exception as e:
            logger.warning(f"Failed to persist workflow {workflow.workflow_id}: {e}")
    
    def _initialize_default_templates(self) -> None:
        """Initialize default workflow templates."""
        # Conversational Query Template
        conversational_template = WorkflowTemplate(
            template_id="conversational_query",
            template_name="Conversational Query Processing",
            description="Standard workflow for processing conversational queries",
            workflow_type="conversational_query",
            step_definitions=[
                {
                    'name': 'Query Analysis',
                    'agent_capability': 'build_query',
                    'timeout': 10.0,
                    'max_retries': 2,
                    'metadata': {'critical': False}
                },
                {
                    'name': 'Data Retrieval',
                    'agent_capability': 'retrieve_data',
                    'timeout': 15.0,
                    'max_retries': 3,
                    'depends_on': ['wf_step_0'],
                    'metadata': {'critical': False}
                },
                {
                    'name': 'Response Formatting',
                    'agent_capability': 'format_response',
                    'timeout': 10.0,
                    'max_retries': 2,
                    'depends_on': ['wf_step_1'],
                    'metadata': {'critical': False}
                }
            ]
        )
        
        # Image Processing Template
        image_processing_template = WorkflowTemplate(
            template_id="image_processing",
            template_name="Image Processing Workflow",
            description="Standard workflow for image analysis and enrichment",
            workflow_type="image_processing",
            step_definitions=[
                {
                    'name': 'Image Analysis',
                    'agent_capability': 'process_image',
                    'timeout': 30.0,
                    'max_retries': 2,
                    'metadata': {'critical': True}
                },
                {
                    'name': 'Entity Enrichment',
                    'agent_capability': 'enrich_entities',
                    'timeout': 45.0,
                    'max_retries': 3,
                    'depends_on': ['wf_step_0'],
                    'metadata': {'critical': True}
                },
                {
                    'name': 'Response Formatting',
                    'agent_capability': 'format_response',
                    'timeout': 10.0,
                    'max_retries': 2,
                    'depends_on': ['wf_step_1'],
                    'metadata': {'critical': False}  # Allow workflow to succeed even if formatting fails
                }
            ]
        )
        
        # Register templates
        self._templates[conversational_template.template_id] = conversational_template
        self._templates[image_processing_template.template_id] = image_processing_template
    
    def _update_workflow_metrics(self, workflow: WorkflowState) -> None:
        """Update performance metrics based on workflow execution."""
        if workflow.total_execution_time_ms > 0:
            total_workflows = self._metrics['workflows_completed'] + self._metrics['workflows_failed']
            if total_workflows > 0:
                current_avg = self._metrics['average_workflow_time_ms']
                self._metrics['average_workflow_time_ms'] = (
                    (current_avg * (total_workflows - 1) + workflow.total_execution_time_ms) / total_workflows
                )
        
        # Update error recovery success rate
        if workflow.recovery_attempts > 0:
            recovery_successes = 1 if workflow.status == WorkflowStatus.COMPLETED else 0
            # Simple rolling average - can be made more sophisticated
            current_rate = self._metrics.get('error_recovery_success_rate', 0.0)
            self._metrics['error_recovery_success_rate'] = (current_rate * 0.9) + (recovery_successes * 0.1)
    
    def _should_reset_workflow_circuit(self) -> bool:
        """Check if workflow circuit breaker should be reset."""
        if not self._circuit_reset_time:
            return False
        return time.time() >= self._circuit_reset_time
    
    def _reset_workflow_circuit(self) -> None:
        """Reset the workflow circuit breaker."""
        self._workflow_circuit_open = False
        self._circuit_reset_time = None
        self._consecutive_workflow_failures = 0
        logger.info("Workflow circuit breaker reset - workflow execution resumed")
    
    def _open_workflow_circuit(self) -> None:
        """Open the workflow circuit breaker."""
        self._workflow_circuit_open = True
        self._circuit_reset_time = time.time() + 300  # Reset after 5 minutes
        logger.warning(f"Workflow circuit breaker opened after {self._consecutive_workflow_failures} failures")
    
    def _is_recoverable_error(self, error: Exception) -> bool:
        """
        Determine if an error is recoverable and workflow should attempt recovery.
        
        Args:
            error: The exception that caused the workflow to fail
            
        Returns:
            True if error is recoverable, False otherwise
        """
        # Define recoverable error types
        recoverable_types = (
            TimeoutError,
            ResourceUnavailableError,
            RetryableError,
            # Add asyncio timeout as recoverable
            asyncio.TimeoutError
        )
        
        # Check if error is of a recoverable type
        if isinstance(error, recoverable_types):
            return True
        
        # Check for specific error messages that indicate temporary issues
        error_str = str(error).lower()
        temporary_error_indicators = [
            'timeout',
            'connection',
            'network',
            'rate limit',
            'quota exceeded',
            'service unavailable',
            'temporary failure'
        ]
        
        for indicator in temporary_error_indicators:
            if indicator in error_str:
                return True
        
        # ValidationError and other permanent errors should not be recovered
        if isinstance(error, ValidationError):
            return False
        
        # Default to non-recoverable for unknown errors to prevent infinite loops
        logger.debug(f"Error type {type(error).__name__} not recognized as recoverable")
        return False
    
    # Public API methods
    
    async def get_workflow_status(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """
        Get comprehensive status information for a workflow.
        
        Args:
            workflow_id: ID of the workflow to check
            
        Returns:
            Dictionary with workflow status and metrics
        """
        workflow = await self._get_workflow(workflow_id)
        if not workflow:
            return None
        
        return {
            'workflow_id': workflow.workflow_id,
            'status': workflow.status.value,
            'progress': workflow.calculate_progress(),
            'steps_total': len(workflow.steps),
            'steps_completed': len(workflow.get_completed_steps()),
            'steps_failed': len(workflow.get_failed_steps()),
            'steps_pending': len(workflow.get_pending_steps()),
            'execution_time_ms': workflow.total_execution_time_ms,
            'tokens_used': workflow.total_tokens_used,
            'error_count': workflow.error_count,
            'recovery_attempts': workflow.recovery_attempts,
            'agents_involved': workflow.agents_involved,
            'last_error': workflow.last_error,
            'created_at': workflow.created_at.isoformat(),
            'updated_at': workflow.updated_at.isoformat()
        }
    
    async def cancel_workflow(self, workflow_id: str) -> bool:
        """
        Cancel a running workflow.
        
        Args:
            workflow_id: ID of the workflow to cancel
            
        Returns:
            True if workflow was cancelled, False if not found or already complete
        """
        workflow = await self._get_workflow(workflow_id)
        if not workflow or workflow.is_complete():
            return False
        
        workflow.status = WorkflowStatus.CANCELLED
        workflow.end_time = datetime.now()
        await self._persist_workflow_state(workflow)
        
        logger.info(f"Workflow {workflow_id} cancelled")
        return True
    
    def register_template(self, template: WorkflowTemplate) -> None:
        """
        Register a new workflow template.
        
        Args:
            template: WorkflowTemplate to register
        """
        self._templates[template.template_id] = template
        logger.info(f"Registered workflow template: {template.template_id}")
    
    def get_available_templates(self) -> List[Dict[str, Any]]:
        """
        Get list of available workflow templates.
        
        Returns:
            List of template metadata
        """
        return [
            {
                'template_id': template.template_id,
                'template_name': template.template_name,
                'description': template.description,
                'workflow_type': template.workflow_type,
                'step_count': len(template.step_definitions),
                'version': template.version,
                'tags': template.tags
            }
            for template in self._templates.values()
        ]
    
    async def _update_dependent_step_payloads(self, completed_step: WorkflowStep, workflow: WorkflowState) -> None:
        """Update payloads of steps that depend on the completed step with its results."""
        if not completed_step.result:
            return
            
        # Find steps that depend on this completed step
        dependent_steps = [
            step for step in workflow.steps 
            if completed_step.step_id in step.depends_on and step.status == StepStatus.PENDING
        ]
        
        for dep_step in dependent_steps:
            # Update payload based on step capability
            if dep_step.agent_capability == 'enrich_entities' and completed_step.agent_capability == 'process_image':
                # Check if this is a duplicate image that should skip enrichment
                if isinstance(completed_step.result, dict):
                    is_duplicate = completed_step.result.get('is_duplicate', False)
                    detection_source = completed_step.result.get('detection_source', '')
                    
                    if is_duplicate and detection_source == 'duplicate':
                        # For duplicate images, skip enrichment and fetch existing enriched event directly
                        logger.info("🔄 Duplicate image detected, attempting to fetch existing enriched event directly")
                        
                        # Try to find existing enriched event for this raw_event_id
                        original_event_id = completed_step.result.get('original_event_id')
                        if original_event_id:
                            try:
                                # Import here to avoid circular imports
                                from google.cloud import firestore
                                db = firestore.Client()
                                
                                # Query for existing enriched events linked to the original raw event
                                # Try both raw_event_id and original_event_id fields
                                enriched_query = db.collection('enriched_events').where('raw_event_id', '==', original_event_id).limit(1)
                                enriched_docs = list(enriched_query.stream())
                                
                                # If not found by raw_event_id, try by segment_phashes from the current result
                                if not enriched_docs:
                                    segment_phashes = completed_step.result.get('segment_phashes', [])
                                    if segment_phashes:
                                        # Query by segment phashes (same logic as smart enrichment orchestrator)
                                        for phash in segment_phashes:
                                            phash_query = db.collection('enriched_events').where('segment_phashes', 'array_contains', phash).limit(1)
                                            phash_docs = list(phash_query.stream())
                                            if phash_docs:
                                                enriched_docs = phash_docs
                                                logger.info(f"✅ Found existing enriched event {phash_docs[0].id} via segment_phash, bypassing enrichment")
                                                break
                                
                                if enriched_docs:
                                    enriched_doc = enriched_docs[0]
                                    enriched_data = enriched_doc.to_dict()
                                    
                                    logger.info(f"✅ Found existing enriched event {enriched_doc.id} for duplicate image, skipping enrichment step")
                                    
                                    # Mark enrichment step as completed with existing data
                                    dep_step.status = StepStatus.COMPLETED
                                    dep_step.result = {
                                        'enriched_event_id': enriched_doc.id,
                                        'enriched_event': enriched_data,
                                        'skipped_duplicate': True,
                                        'original_event_id': original_event_id,
                                        'enrichment_time_ms': 0,  # No time spent on enrichment
                                        'entities_processed': len(enriched_data.get('entities', [])),
                                        'metadata': {
                                            'source': 'duplicate_reuse',
                                            'cost_saved': True
                                        }
                                    }
                                    
                                    # Update workflow step completion
                                    dep_step.end_time = datetime.now()
                                    dep_step.execution_time_ms = 0
                                    
                                    logger.info(f"⚡ Enrichment step bypassed for duplicate image, saved processing time")
                                    
                                    # Also update response formatter step with enriched data
                                    response_step = next((s for s in workflow.steps if s.agent_capability == 'format_response'), None)
                                    if response_step and response_step.status == StepStatus.PENDING:
                                        response_step.payload.update({
                                            'enriched_data': dep_step.result,
                                            'data': dep_step.result,
                                            'original_image_data': completed_step.result
                                        })
                                        logger.debug("Updated response formatter with enriched data from bypassed enrichment")
                                    
                                    continue  # Skip normal payload update
                                    
                            except Exception as e:
                                logger.warning(f"Failed to fetch existing enriched event for duplicate: {e}")
                                # Fall through to normal enrichment process
                    
                    # Normal enrichment process for non-duplicates or when direct fetch fails
                    dep_step.payload.update({
                        'raw_event_data': completed_step.result,
                        'raw_event_id': completed_step.result.get('raw_event_id'),
                        'extracted_entities': completed_step.result.get('extracted_entities', [])
                    })
                    
            elif dep_step.agent_capability == 'format_response':
                # Pass previous step results to response formatter
                if isinstance(completed_step.result, dict):
                    dep_step.payload.update({
                        'enriched_data': completed_step.result,
                        'data': completed_step.result
                    })
                    # Also get original image data from first step
                    first_step = next((s for s in workflow.steps if s.agent_capability == 'process_image'), None)
                    if first_step and first_step.result:
                        dep_step.payload.update({
                            'original_image_data': first_step.result
                        })
    
    def get_workflow_metrics(self) -> Dict[str, Any]:
        """
        Get comprehensive workflow management metrics.
        
        Returns:
            Dictionary containing performance and operational metrics
        """
        return {
            'workflow_metrics': self._metrics.copy(),
            'active_workflows': len(self._active_workflows),
            'available_templates': len(self._templates),
            'circuit_breaker_status': {
                'is_open': self._workflow_circuit_open,
                'consecutive_failures': self._consecutive_workflow_failures,
                'threshold': self._circuit_breaker_threshold
            },
            'system_status': 'operational' if not self._workflow_circuit_open else 'degraded'
        }
    
    async def cleanup_completed_workflows(self, max_age_hours: int = 24) -> int:
        """
        Clean up completed workflows older than specified age.
        
        Args:
            max_age_hours: Maximum age in hours for completed workflows
            
        Returns:
            Number of workflows cleaned up
        """
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        cleaned_count = 0
        
        workflows_to_remove = []
        for workflow_id, workflow in self._active_workflows.items():
            if (workflow.is_complete() and 
                workflow.updated_at < cutoff_time):
                workflows_to_remove.append(workflow_id)
        
        for workflow_id in workflows_to_remove:
            del self._active_workflows[workflow_id]
            cleaned_count += 1
        
        logger.info(f"Cleaned up {cleaned_count} completed workflows")
        return cleaned_count
    
    async def shutdown(self) -> None:
        """Gracefully shutdown the workflow manager."""
        logger.info("Shutting down WorkflowManager")
        
        self._shutdown_requested = True
        
        # Wait for active workflows to complete (with timeout)
        if self._active_workflows:
            logger.info(f"Waiting for {len(self._active_workflows)} active workflows to complete")
            
            # Give workflows time to complete gracefully
            await asyncio.sleep(5.0)
            
            # Force save state for any remaining workflows
            for workflow in self._active_workflows.values():
                await self._persist_workflow_state(workflow)
        
        # Clear active workflows
        self._active_workflows.clear()
        
        logger.info("WorkflowManager shutdown completed")