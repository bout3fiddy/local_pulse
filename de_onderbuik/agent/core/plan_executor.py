"""
Dynamic Plan Executor for AI-powered workflow generation.

This module implements the PlanExecutor, which uses OpenRouter LLM to dynamically
generate and execute workflow plans for complex queries that don't fit static templates.
It bridges the gap between user intent and agent capabilities through AI planning.
"""

import asyncio
import hashlib
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import re
import time
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field

from .registry import AgentRegistry
from .protocols import AgentTask, AgentResult, TaskStatus
from ...clients.llm.openrouter_client import OpenRouterClient
from ...utils.cache_manager import CacheManager

logger = get_logger(__name__)

# Constants
DEFAULT_MAX_TOKENS = 2000
PLANNING_TEMPERATURE = 0.2
PLAN_CACHE_TTL_SECONDS = 3600
MAX_QUERY_LENGTH = 200
MAX_PLAN_STEPS = 12

# JSON Schema for plan validation
PLAN_SCHEMA = {
    "type": "object",
    "required": ["plan_id", "query", "steps"],
    "properties": {
        "plan_id": {"type": "string"},
        "query": {"type": "string"},
        "estimated_tokens": {"type": "integer", "minimum": 0},
        "estimated_duration_seconds": {"type": "number", "minimum": 0},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["step_id", "capability", "agent_type", "inputs"],
                "properties": {
                    "step_id": {"type": "string"},
                    "capability": {"type": "string"},
                    "agent_type": {"type": "string"},
                    "inputs": {"type": "object"},
                    "dependencies": {"type": "array", "items": {"type": "string"}},
                    "outputs": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "number", "minimum": 1},
                    "max_retries": {"type": "integer", "minimum": 0}
                }
            },
            "maxItems": MAX_PLAN_STEPS
        }
    }
}


@dataclass
class PlanStep:
    """Represents a single step in a dynamic execution plan."""
    step_id: str
    capability: str
    agent_type: str
    inputs: Dict[str, Any]
    dependencies: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    timeout_seconds: float = 30.0
    retry_count: int = 0
    max_retries: int = 2


@dataclass
class ExecutionPlan:
    """Represents a complete dynamic execution plan."""
    plan_id: str
    query: str
    steps: List[PlanStep]
    estimated_tokens: int
    estimated_duration_seconds: float
    fallback_workflow: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


@dataclass
class PlanExecution:
    """Tracks the execution state of a plan."""
    plan_id: str
    status: TaskStatus
    completed_steps: List[str] = field(default_factory=list)
    failed_steps: List[str] = field(default_factory=list)
    step_results: Dict[str, AgentResult] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    error: Optional[str] = None


class PlanExecutor:
    """
    AI-powered dynamic plan executor using OpenRouter LLM.
    
    Generates and executes dynamic workflows for complex queries that require
    multi-step agent coordination beyond static workflow templates.
    """
    
    def __init__(self, registry: AgentRegistry, openrouter_client: OpenRouterClient,
                 cache_manager: Optional[CacheManager] = None,
                 max_concurrent_steps: int = 3,
                 enable_caching: bool = True):
        """
        Initialize the PlanExecutor.
        
        Args:
            registry: Agent registry for capability discovery and agent access
            openrouter_client: OpenRouter LLM client for plan generation
            cache_manager: Optional cache for plan storage
            max_concurrent_steps: Maximum parallel step execution
            enable_caching: Whether to cache generated plans
        """
        self.registry = registry
        self.openrouter_client = openrouter_client
        self.cache_manager = cache_manager
        self.max_concurrent_steps = max_concurrent_steps
        self.enable_caching = enable_caching
        
        # Internal state
        self._active_executions: Dict[str, PlanExecution] = {}
        self._plan_cache: Dict[str, ExecutionPlan] = {}
        self._metrics = {
            'plans_generated': 0,
            'plans_executed': 0,
            'successful_executions': 0,
            'failed_executions': 0,
            'total_planning_time_ms': 0,
            'total_execution_time_ms': 0,
            'cache_hits': 0,
            'cache_misses': 0
        }
        
        logger.info("🎯 PlanExecutor initialized with dynamic AI planning")
    
    def _sanitize_query(self, query: str) -> str:
        """
        Sanitize user query to prevent prompt injection.
        
        Args:
            query: Raw user query
            
        Returns:
            Sanitized query string
        """
        if not query:
            return ""
        
        # Remove potential injection patterns and normalize whitespace
        sanitized = re.sub(r'["\n\r\t]', ' ', query)
        sanitized = re.sub(r'\s+', ' ', sanitized).strip()
        
        # Limit length to prevent oversized queries
        return sanitized[:MAX_QUERY_LENGTH]
    
    def _safe_parse_plan_json(self, json_str: str) -> Optional[Dict[str, Any]]:
        """
        Safely parse and validate plan JSON with schema validation.
        
        Args:
            json_str: JSON string from LLM response
            
        Returns:
            Parsed and validated data or None if invalid
        """
        try:
            data = json.loads(json_str)
            
            # Basic validation - full jsonschema validation would require dependency
            if not isinstance(data, dict):
                logger.error("Plan JSON must be an object")
                return None
                
            required_fields = ["plan_id", "query", "steps"]
            for field in required_fields:
                if field not in data:
                    logger.error(f"Missing required field: {field}")
                    return None
            
            if not isinstance(data["steps"], list):
                logger.error("Steps must be an array")
                return None
                
            if len(data["steps"]) > MAX_PLAN_STEPS:
                logger.error(f"Too many steps: {len(data['steps'])} > {MAX_PLAN_STEPS}")
                return None
            
            return data
            
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in plan response: {e}")
            return None
    
    async def generate_plan(self, query: str, user_context: Optional[Dict[str, Any]] = None,
                          max_steps: int = 8, planning_timeout: float = 15.0) -> Optional[ExecutionPlan]:
        """
        Generate a dynamic execution plan for a complex query.
        
        Args:
            query: User query that needs dynamic planning
            user_context: Additional context for planning
            max_steps: Maximum number of steps in the plan
            planning_timeout: Timeout for plan generation
            
        Returns:
            Generated execution plan or None if planning failed
        """
        start_time = time.time()
        
        try:
            # Check cache first
            cache_key = self._get_plan_cache_key(query, user_context)
            if self.enable_caching and cache_key in self._plan_cache:
                logger.info(f"📋 Using cached plan for query: {query[:50]}...")
                self._metrics['cache_hits'] += 1
                return self._plan_cache[cache_key]
            
            self._metrics['cache_misses'] += 1
            
            # Get available capabilities from registry
            available_capabilities = self.registry.get_capabilities()
            agent_info = self._get_agent_capability_info()
            
            # Sanitize query to prevent prompt injection
            sanitized_query = self._sanitize_query(query)
            
            # Generate planning prompt with sanitized input
            planning_prompt = self._create_planning_prompt(
                sanitized_query, user_context or {}, available_capabilities, agent_info, max_steps
            )
            
            logger.info(f"🤖 Generating dynamic plan for query: {sanitized_query[:50]}...")
            
            # Call OpenRouter LLM for plan generation
            response = await self.openrouter_client.generate_async(
                prompt=planning_prompt,
                max_tokens=DEFAULT_MAX_TOKENS,
                temperature=PLANNING_TEMPERATURE
            )
            
            # Parse the plan from LLM response with safe parsing
            plan = self._parse_plan_response(response['content'], sanitized_query, user_context or {})
            
            if plan:
                # Cache the plan if enabled
                if self.enable_caching:
                    self._plan_cache[cache_key] = plan
                    
                    # Also cache to persistent storage if available
                    if self.cache_manager:
                        await self.cache_manager.set(
                            f"plan:{cache_key}",
                            json.dumps(self._plan_to_dict(plan)),
                            ttl=PLAN_CACHE_TTL_SECONDS
                        )
                
                self._metrics['plans_generated'] += 1
                planning_time = (time.time() - start_time) * 1000
                self._metrics['total_planning_time_ms'] += planning_time
                
                logger.info(f"✅ Generated plan with {len(plan.steps)} steps in {planning_time:.1f}ms")
                return plan
            
            else:
                logger.error("Failed to parse valid plan from LLM response")
                return None
                
        except Exception as e:
            logger.error(f"Plan generation failed: {e}")
            return None
    
    async def execute_plan(self, plan: ExecutionPlan, task_id: str) -> AgentResult:
        """
        Execute a dynamic plan with dependency resolution and error handling.
        
        Args:
            plan: The execution plan to run
            task_id: Unique identifier for this execution
            
        Returns:
            Aggregated result of the plan execution
        """
        execution_start = time.time()
        execution = PlanExecution(plan_id=plan.plan_id, status=TaskStatus.SUCCESS)
        self._active_executions[task_id] = execution
        
        try:
            logger.info(f"🚀 Starting plan execution: {plan.plan_id} with {len(plan.steps)} steps")
            
            # Build dependency graph
            dependency_graph = self._build_dependency_graph(plan.steps)
            executed_steps: Dict[str, AgentResult] = {}
            
            # Execute steps in dependency order
            while len(executed_steps) < len(plan.steps):
                # Find steps that can be executed (dependencies met)
                ready_steps = [
                    step for step in plan.steps
                    if (step.step_id not in executed_steps and 
                        step.step_id not in execution.failed_steps and
                        all(dep in executed_steps for dep in step.dependencies))
                ]
                
                if not ready_steps:
                    # Check if we have failed steps blocking progress
                    remaining_steps = [s for s in plan.steps if s.step_id not in executed_steps]
                    if remaining_steps and execution.failed_steps:
                        execution.status = TaskStatus.FAILURE
                        execution.error = f"Cannot proceed: {len(execution.failed_steps)} steps failed"
                        break
                    elif not remaining_steps:
                        break  # All steps completed
                    else:
                        execution.status = TaskStatus.FAILURE
                        execution.error = "Dependency deadlock detected"
                        break
                
                # Execute ready steps in parallel (up to max_concurrent_steps)
                concurrent_tasks = []
                for step in ready_steps[:self.max_concurrent_steps]:
                    task = self._execute_step(step, executed_steps, task_id)
                    concurrent_tasks.append((step.step_id, task))
                
                # Wait for current batch to complete
                for step_id, task in concurrent_tasks:
                    try:
                        result = await task
                        executed_steps[step_id] = result
                        execution.step_results[step_id] = result
                        
                        if result.status == TaskStatus.SUCCESS:
                            execution.completed_steps.append(step_id)
                        else:
                            execution.failed_steps.append(step_id)
                            logger.warning(f"Step {step_id} failed: {result.error}")
                            
                    except Exception as e:
                        execution.failed_steps.append(step_id)
                        logger.error(f"Step {step_id} execution failed: {e}")
            
            # Determine final status
            if len(execution.completed_steps) == len(plan.steps):
                execution.status = TaskStatus.SUCCESS
                logger.info(f"✅ Plan execution completed successfully: {len(execution.completed_steps)} steps")
            elif len(execution.completed_steps) > 0:
                execution.status = TaskStatus.PARTIAL
                logger.warning(f"⚠️ Plan execution partially completed: {len(execution.completed_steps)}/{len(plan.steps)} steps")
            else:
                execution.status = TaskStatus.FAILURE
                execution.error = execution.error or "All steps failed"
                logger.error(f"❌ Plan execution failed completely")
            
            # Update metrics
            self._metrics['plans_executed'] += 1
            if execution.status == TaskStatus.SUCCESS:
                self._metrics['successful_executions'] += 1
            else:
                self._metrics['failed_executions'] += 1
            
            execution_time = (time.time() - execution_start) * 1000
            self._metrics['total_execution_time_ms'] += execution_time
            execution.completed_at = time.time()
            
            # Aggregate results
            final_result = self._aggregate_step_results(plan, execution, task_id, execution_time)
            return final_result
            
        except Exception as e:
            logger.error(f"Plan execution failed with exception: {e}")
            execution.status = TaskStatus.FAILURE
            execution.error = str(e)
            execution.completed_at = time.time()
            
            return AgentResult(
                task_id=task_id,
                status=TaskStatus.FAILURE,
                tokens_used=0,
                execution_time_ms=(time.time() - execution_start) * 1000,
                error=f"Plan execution failed: {e}",
                error_type="PlanExecutionError"
            )
        
        finally:
            # Clean up
            if task_id in self._active_executions:
                del self._active_executions[task_id]
    
    def _create_planning_prompt(self, query: str, user_context: Dict[str, Any],
                              available_capabilities: List[str], agent_info: Dict[str, Dict[str, Any]],
                              max_steps: int) -> str:
        """Create a structured prompt for LLM planning."""
        
        context_str = ""
        if user_context:
            context_str = f"\nUser Context: {json.dumps(user_context, indent=2)}"
        
        agent_details = []
        for agent_type, info in agent_info.items():
            caps = ", ".join(info['capabilities'])
            agent_details.append(f"- {agent_type}: {caps} (max_tokens: {info['max_tokens']})")
        
        prompt = f"""You are an AI planning assistant for a local events system. Generate a detailed execution plan for the following query.

Query: "{query}"{context_str}

Available Agents and Capabilities:
{chr(10).join(agent_details)}

Instructions:
1. Break down the query into logical steps that use the available capabilities
2. Each step should map to exactly one capability from the available list
3. Include dependencies between steps (which steps must complete before others)
4. Estimate token usage and execution time for each step
5. Maximum {max_steps} steps allowed
6. Use parallel execution where possible (steps without dependencies)

Return a JSON plan with this exact structure:
{{
    "plan_id": "plan_<timestamp>",
    "query": "{query}",
    "estimated_tokens": <total_estimated_tokens>,
    "estimated_duration_seconds": <total_estimated_seconds>,
    "steps": [
        {{
            "step_id": "step_1",
            "capability": "<capability_name>",
            "agent_type": "<agent_type>",
            "inputs": {{
                "param1": "value1",
                "param2": "value2"
            }},
            "dependencies": [],
            "outputs": ["output1", "output2"],
            "timeout_seconds": 30.0,
            "max_retries": 2
        }}
    ],
    "fallback_workflow": null
}}

Important:
- Use only capabilities from the available list: {', '.join(available_capabilities)}
- Each capability must map to the correct agent_type from the agent info above
- Dependencies should reference step_ids of prerequisite steps
- Include realistic token and time estimates
- Focus on the core task - avoid unnecessary enrichment unless specifically requested"""

        return prompt
    
    def _get_agent_capability_info(self) -> Dict[str, Dict[str, Any]]:
        """Get detailed information about agents and their capabilities."""
        agent_info = {}
        
        for agent_type in self.registry.get_registered_agent_types():
            agent = self.registry.get_agent(agent_type)
            if agent:
                agent_info[agent_type] = {
                    'capabilities': agent.capabilities,
                    'max_tokens': agent.max_context_tokens
                }
        
        return agent_info
    
    def _parse_plan_response(self, llm_response: str, query: str, 
                           user_context: Dict[str, Any]) -> Optional[ExecutionPlan]:
        """Parse and validate the LLM-generated plan."""
        try:
            # Clean response (remove code blocks if present)
            cleaned_response = llm_response.strip()
            if cleaned_response.startswith('```json'):
                cleaned_response = cleaned_response[7:]
            if cleaned_response.startswith('```'):
                cleaned_response = cleaned_response[3:]
            if cleaned_response.endswith('```'):
                cleaned_response = cleaned_response[:-3]
            cleaned_response = cleaned_response.strip()
            
            # Parse JSON safely with validation
            plan_data = self._safe_parse_plan_json(cleaned_response)
            if not plan_data:
                return None
            
            # Parse steps
            steps = []
            for step_data in plan_data['steps']:
                try:
                    step = PlanStep(
                        step_id=step_data['step_id'],
                        capability=step_data['capability'],
                        agent_type=step_data['agent_type'],
                        inputs=step_data.get('inputs', {}),
                        dependencies=step_data.get('dependencies', []),
                        outputs=step_data.get('outputs', []),
                        timeout_seconds=step_data.get('timeout_seconds', 30.0),
                        max_retries=step_data.get('max_retries', 2)
                    )
                    
                    # Validate capability exists
                    if step.capability not in self.registry.get_capabilities():
                        logger.warning(f"Step {step.step_id} uses unknown capability: {step.capability}")
                        continue
                    
                    # Validate agent type
                    if step.agent_type not in self.registry.get_registered_agent_types():
                        logger.warning(f"Step {step.step_id} uses unknown agent type: {step.agent_type}")
                        continue
                    
                    steps.append(step)
                    
                except KeyError as e:
                    logger.warning(f"Invalid step data, missing field {e}")
                    continue
            
            if not steps:
                logger.error("No valid steps found in plan")
                return None
            
            # Create execution plan
            plan = ExecutionPlan(
                plan_id=plan_data.get('plan_id', f"plan_{int(time.time())}"),
                query=query,
                steps=steps,
                estimated_tokens=plan_data.get('estimated_tokens', 1000),
                estimated_duration_seconds=plan_data.get('estimated_duration_seconds', 60.0),
                fallback_workflow=plan_data.get('fallback_workflow'),
                metadata={'user_context': user_context, 'llm_response': llm_response[:500]}
            )
            
            return plan
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse plan JSON: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to parse plan response: {e}")
            return None
    
    async def _execute_step(self, step: PlanStep, context: Dict[str, AgentResult], 
                           task_id: str) -> AgentResult:
        """Execute a single plan step."""
        try:
            logger.info(f"🔄 Executing step {step.step_id} using {step.agent_type}")
            
            # Prepare step inputs with context from previous steps
            step_inputs = step.inputs.copy()
            
            # Inject outputs from dependency steps
            for dep_step_id in step.dependencies:
                if dep_step_id in context:
                    dep_result = context[dep_step_id]
                    if dep_result.result:
                        step_inputs[f"{dep_step_id}_result"] = dep_result.result
            
            # Create agent task
            agent_task = AgentTask(
                task_id=f"{task_id}_{step.step_id}",
                capability=step.capability,
                payload=step_inputs,
                timeout_seconds=step.timeout_seconds,
                max_retries=step.max_retries
            )
            
            # Get agent and execute
            agent = self.registry.get_agent(step.agent_type)
            if not agent:
                return AgentResult(
                    task_id=agent_task.task_id,
                    status=TaskStatus.FAILURE,
                    tokens_used=0,
                    execution_time_ms=0,
                    error=f"Agent {step.agent_type} not available",
                    error_type="AgentNotFoundError"
                )
            
            # Execute with retry
            for attempt in range(step.max_retries + 1):
                try:
                    result = await agent.execute(agent_task)
                    if result.status == TaskStatus.SUCCESS:
                        return result
                    elif attempt < step.max_retries:
                        logger.warning(f"Step {step.step_id} attempt {attempt + 1} failed, retrying...")
                        await asyncio.sleep(min(2 ** attempt, 10))  # Exponential backoff
                    else:
                        return result
                        
                except Exception as e:
                    if attempt < step.max_retries:
                        logger.warning(f"Step {step.step_id} attempt {attempt + 1} failed: {e}")
                        await asyncio.sleep(min(2 ** attempt, 10))
                    else:
                        return AgentResult(
                            task_id=agent_task.task_id,
                            status=TaskStatus.FAILURE,
                            tokens_used=0,
                            execution_time_ms=0,
                            error=str(e),
                            error_type="StepExecutionError"
                        )
            
        except Exception as e:
            logger.error(f"Step {step.step_id} execution failed: {e}")
            return AgentResult(
                task_id=f"{task_id}_{step.step_id}",
                status=TaskStatus.FAILURE,
                tokens_used=0,
                execution_time_ms=0,
                error=str(e),
                error_type="StepExecutionError"
            )
    
    def _build_dependency_graph(self, steps: List[PlanStep]) -> Dict[str, List[str]]:
        """Build a dependency graph from plan steps."""
        graph = {}
        for step in steps:
            graph[step.step_id] = step.dependencies.copy()
        return graph
    
    def _aggregate_step_results(self, plan: ExecutionPlan, execution: PlanExecution,
                              task_id: str, execution_time_ms: float) -> AgentResult:
        """Aggregate results from all executed steps."""
        
        # Calculate total tokens used
        total_tokens = sum(result.tokens_used for result in execution.step_results.values())
        
        # Collect all successful results
        successful_results = {
            step_id: result.result
            for step_id, result in execution.step_results.items()
            if result.status == TaskStatus.SUCCESS and result.result is not None
        }
        
        # Build final result
        final_result = {
            'plan_execution': {
                'plan_id': plan.plan_id,
                'query': plan.query,
                'total_steps': len(plan.steps),
                'completed_steps': len(execution.completed_steps),
                'failed_steps': len(execution.failed_steps),
                'execution_status': execution.status.value
            },
            'step_results': successful_results,
            'metadata': {
                'execution_time_ms': execution_time_ms,
                'tokens_used': total_tokens,
                'timestamp': datetime.now().isoformat(),
                'plan_metadata': plan.metadata
            }
        }
        
        # Include error information if applicable
        if execution.error:
            final_result['execution_error'] = execution.error
        
        return AgentResult(
            task_id=task_id,
            status=execution.status,
            tokens_used=total_tokens,
            execution_time_ms=execution_time_ms,
            result=final_result,
            error=execution.error,
            error_type="PlanExecutionError" if execution.status == TaskStatus.FAILURE else None,
            metadata={
                'plan_executor': True,
                'dynamic_planning': True,
                'steps_executed': len(execution.completed_steps)
            }
        )
    
    def _get_plan_cache_key(self, query: str, user_context: Dict[str, Any]) -> str:
        """Generate a cache key for plan storage."""        
        content = f"{query}:{json.dumps(user_context, sort_keys=True)}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _plan_to_dict(self, plan: ExecutionPlan) -> Dict[str, Any]:
        """Convert ExecutionPlan to dictionary for serialization."""
        return {
            'plan_id': plan.plan_id,
            'query': plan.query,
            'steps': [
                {
                    'step_id': step.step_id,
                    'capability': step.capability,
                    'agent_type': step.agent_type,
                    'inputs': step.inputs,
                    'dependencies': step.dependencies,
                    'outputs': step.outputs,
                    'timeout_seconds': step.timeout_seconds,
                    'max_retries': step.max_retries
                }
                for step in plan.steps
            ],
            'estimated_tokens': plan.estimated_tokens,
            'estimated_duration_seconds': plan.estimated_duration_seconds,
            'fallback_workflow': plan.fallback_workflow,
            'metadata': plan.metadata,
            'created_at': plan.created_at
        }
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get current PlanExecutor metrics."""
        return {
            'plan_executor_metrics': self._metrics.copy(),
            'active_executions': len(self._active_executions),
            'cached_plans': len(self._plan_cache),
            'timestamp': datetime.now().isoformat()
        }
    
    def get_active_executions(self) -> Dict[str, Dict[str, Any]]:
        """Get information about currently active plan executions."""
        return {
            task_id: {
                'plan_id': execution.plan_id,
                'status': execution.status.value,
                'completed_steps': len(execution.completed_steps),
                'failed_steps': len(execution.failed_steps),
                'elapsed_seconds': time.time() - execution.started_at
            }
            for task_id, execution in self._active_executions.items()
        }
    
    async def cleanup(self):
        """Clean up resources and cancel active executions."""
        logger.info("🧹 Cleaning up PlanExecutor resources...")
        
        # Cancel active executions properly
        if self._active_executions:
            logger.info(f"Cancelling {len(self._active_executions)} active executions")
            
            # Create list of cleanup tasks
            cleanup_tasks = []
            for task_id, execution in self._active_executions.items():
                # Note: In a real implementation, we would track running tasks
                # For now, we just log the cleanup
                logger.debug(f"Cleaning up execution {task_id}")
            
            # Wait for any cleanup tasks if they exist
            if cleanup_tasks:
                try:
                    await asyncio.gather(*cleanup_tasks, return_exceptions=True)
                except Exception as e:
                    logger.warning(f"Error during task cleanup: {e}")
            
            self._active_executions.clear()
        
        # Clear caches
        self._plan_cache.clear()
        
        logger.info("✅ PlanExecutor cleanup completed")