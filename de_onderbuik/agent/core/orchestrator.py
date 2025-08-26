"""
Master orchestration layer for coordinating complex workflows and agent interactions.

This module implements the top-level MasterOrchestrator that provides unified entry
points for all system capabilities, supporting both static workflows for common
patterns and dynamic AI-generated plans for complex queries.

Key Features:
- Dual-mode operation: Static workflows and dynamic planning
- Comprehensive agent coordination and health monitoring
- Advanced error handling with graceful degradation
- Performance monitoring and metrics collection
- Integration with Phase 1 agents and external systems
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
import time
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional, Union

from de_onderbuik.agent.core.base_agent import BaseOrchestratorAgent
from de_onderbuik.agent.core.registry import AgentRegistry
from de_onderbuik.agent.core.protocols import (
    AgentTask, 
    AgentResult, 
    TaskStatus, 
    RequestType,
    OrchestratorRequest
)
from de_onderbuik.agent.core.exceptions import (
    AgentError,
    ValidationError, 
    TimeoutError,
    ResourceUnavailableError
)
from de_onderbuik.utils.cache_manager import CacheManager
from de_onderbuik.agent.core.workflow_manager import WorkflowManager
from de_onderbuik.agent.core.plan_executor import PlanExecutor
from de_onderbuik.clients.llm.openrouter_client import OpenRouterClient

# Import Phase 1 agents
from de_onderbuik.agent.agents.static.query_builder import QueryBuilderAgent
from de_onderbuik.agent.agents.static.data_retrieval import DataRetrievalAgent
from de_onderbuik.agent.agents.dynamic.llm_response_formatter import LLMResponseFormatterAgent
from de_onderbuik.agent.agents.dynamic.image_processing import ImageProcessingAgent
from de_onderbuik.agent.agents.dynamic.smart_enrichment_orchestrator import SmartEnrichmentOrchestratorAgent

logger = get_logger(__name__)


class ExecutionMode:
    """Constants for execution modes."""
    STATIC = "static"
    DYNAMIC = "dynamic"


class WorkflowType:
    """Constants for predefined workflow types."""
    CONVERSATIONAL_QUERY = "conversational_query"
    IMAGE_PROCESSING = "image_processing"
    ENRICHMENT_REQUEST = "enrichment_request"


class MasterOrchestrator(BaseOrchestratorAgent):
    """
    Top-level orchestrator that coordinates all system workflows.
    
    Supports dual-mode operation:
    - Static Mode: Pre-defined workflows for common patterns
    - Dynamic Mode: AI-generated plans for complex queries (implemented in Step 3)
    
    The orchestrator provides unified entry points for external systems and
    manages complex multi-agent workflows with comprehensive error handling,
    performance monitoring, and graceful degradation.
    """
    
    def __init__(self, project_id: Optional[str] = None, enable_caching: bool = True,
                 openrouter_api_key: Optional[str] = None):
        """
        Initialize the MasterOrchestrator with agent registry and utilities.
        
        Args:
            project_id: Optional GCP project ID for cache utilities
            enable_caching: Whether to enable caching functionality
            openrouter_api_key: Optional OpenRouter API key for dynamic planning
        """
        super().__init__()
        self.project_id = project_id  # Store project_id for agent initialization
        self.registry = AgentRegistry()
        self.cache_manager = CacheManager(
            collection_name='orchestrator_cache',
            project_id=project_id
        ) if enable_caching else None
        
        # Workflow management components
        self.workflow_manager = WorkflowManager(self.registry, self.cache_manager)
        self.plan_executor = None  # Will be initialized during setup
        self.openrouter_api_key = openrouter_api_key
        self._openrouter_client = None  # Track for proper cleanup
        
        # State tracking
        self._agents_initialized = False
        self._static_workflows = {}
        
        # Performance and reliability metrics (keep base agent metrics)
        self._metrics.update({
            'static_workflows_executed': 0,
            'dynamic_workflows_executed': 0,  # For Step 3
            'total_execution_time_ms': 0.0,
            'error_count': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'cache_hit_rate': 0.0,
            'average_response_time_ms': 0.0,
            'workflow_success_rates': {}
        })
        
        # Error tracking for circuit breaker pattern
        self._consecutive_errors = 0
        self._circuit_breaker_threshold = 5
        self._circuit_open = False
        self._circuit_reset_time = None
        
        logger.info(f"MasterOrchestrator initialized with ID: {self.agent_id}")
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return "master_orchestrator"
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this orchestrator supports."""
        return [
            "process_conversational_request",
            "process_image_request",
            "coordinate_workflows",
            "execute_dynamic_plan",  # For Step 3
            "health_check",
            "get_metrics"
        ]
    
    @property
    def workflow_capabilities(self) -> List[str]:
        """Return workflow-level capabilities for orchestration planning."""
        return [
            "static_workflow_execution",
            "agent_coordination", 
            "error_recovery",
            "performance_monitoring",
            "cache_management"
        ]
    
    @property
    def max_context_tokens(self) -> int:
        """Return maximum context tokens for complex orchestration."""
        return 10_000_000  # Very high limit for orchestration routing (doesn't process directly)
    
    async def initialize(self) -> None:
        """
        Initialize all Phase 1 agents and set up static workflows.
        
        This method must be called before the orchestrator can process requests.
        It registers all Phase 1 agents and sets up predefined workflows.
        
        Raises:
            ValidationError: If agent initialization fails
            ResourceUnavailableError: If required resources are unavailable
        """
        if self._agents_initialized:
            logger.warning("Orchestrator already initialized, skipping")
            return
        
        try:
            logger.info("Initializing MasterOrchestrator agents and workflows")
            
            # Initialize and register Phase 1 agents
            await self._initialize_phase1_agents()
            
            # Initialize PlanExecutor for dynamic planning
            await self._initialize_plan_executor()
            
            # Set up static workflow templates
            await self._setup_static_workflows()
            
            # Validate system readiness
            await self._validate_system_readiness()
            
            self._agents_initialized = True
            logger.info("MasterOrchestrator initialization completed successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize MasterOrchestrator: [initialization_error]")
            raise ResourceUnavailableError(
                self.agent_type, "initialization", 
                "orchestrator", f"Initialization failed: {type(e).__name__}"
            )
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Internal execution logic for orchestrator tasks.
        
        Routes tasks to appropriate handlers based on capability.
        
        Args:
            task: The orchestration task to execute
            
        Returns:
            AgentResult containing orchestration results
        """
        start_time = time.time()
        
        try:
            # Ensure orchestrator is initialized
            if not self._agents_initialized:
                await self.initialize()
            
            # Check circuit breaker
            if self._circuit_open:
                if self._should_reset_circuit():
                    self._reset_circuit()
                else:
                    raise ResourceUnavailableError(
                        self.agent_type, task.task_id,
                        "orchestrator", "Circuit breaker is open"
                    )
            
            # Route to appropriate handler
            result = await self._route_task(task)
            
            # Update metrics and circuit breaker
            execution_time = (time.time() - start_time) * 1000
            self._update_success_metrics(task.capability, execution_time)
            self._consecutive_errors = 0
            
            return result
            
        except Exception as e:
            # Handle errors and update circuit breaker
            execution_time = (time.time() - start_time) * 1000
            self._update_error_metrics(task.capability, execution_time)
            self._consecutive_errors += 1
            
            if self._consecutive_errors >= self._circuit_breaker_threshold:
                self._open_circuit()
            
            # Return structured error result
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Orchestration failed: {type(e).__name__}",
                error_type=type(e).__name__
            )
    
    async def _route_task(self, task: AgentTask) -> AgentResult:
        """
        Route task to the appropriate handler based on capability.
        
        Args:
            task: The task to route
            
        Returns:
            AgentResult from the appropriate handler
        """
        capability = task.capability
        payload = task.payload
        
        if capability == "process_conversational_request":
            return await self._process_conversational_request(task)
        elif capability == "process_image_request":
            return await self._process_image_request(task)
        elif capability == "coordinate_workflows":
            return await self._coordinate_workflows(task)
        elif capability == "execute_dynamic_plan":
            return await self._execute_dynamic_plan(task)
        elif capability == "health_check":
            return await self._perform_health_check(task)
        elif capability == "get_metrics":
            return await self._get_metrics(task)
        else:
            raise ValidationError(
                self.agent_type, task.task_id,
                "capability", f"Unknown capability: {capability}"
            )
    
    async def _process_conversational_request(self, task: AgentTask) -> AgentResult:
        """
        Process conversational queries with smart routing.
        
        Uses static workflows for common patterns or dynamic planning for complex queries.
        
        Args:
            task: Task containing conversational query
            
        Returns:
            AgentResult with formatted response
        """
        try:
            payload = task.payload
            query = payload.get('query', '')
            source = payload.get('source', 'api')
            user_context = payload.get('user_context', {})
            
            # Check if dynamic planning should be used
            if self._should_use_dynamic_planning(query, user_context):
                logger.info(f"🎯 Using dynamic planning for complex query: {query[:50]}...")
                
                # Route to dynamic planning
                dynamic_task = AgentTask(
                    task_id=task.task_id,
                    capability="execute_dynamic_plan",
                    payload=payload,
                    timeout_seconds=task.timeout_seconds
                )
                return await self._execute_dynamic_plan(dynamic_task)
            
            # Use static workflow for standard queries
            workflow_id = f"conv_{uuid.uuid4().hex[:8]}"
            logger.info(f"📋 Processing conversational request with static workflow {workflow_id}")
            
            if not query:
                raise ValidationError(
                    self.agent_type, task.task_id,
                    "query", "Query cannot be empty"
                )
            
            # Create workflow context
            workflow_context = {
                'query': query,
                'source': source,
                'user_context': user_context,
                'orchestrator_task_id': task.task_id
            }
            
            # Create workflow from template
            workflow = await self.workflow_manager.create_workflow_from_template(
                template_id="conversational_query",
                workflow_id=workflow_id,
                context=workflow_context
            )
            
            # Update step payloads with actual data
            if len(workflow.steps) >= 3:
                # Query building step
                workflow.steps[0].payload = {
                    'query': query,
                    'context': user_context
                }
                
                # Data retrieval step (payload will be updated during execution)
                workflow.steps[1].payload = {
                    'query_result': None,  # Will be filled by previous step
                    'filters': user_context.get('filters', {}),
                    'limit': user_context.get('limit', 10)
                }
                
                # Response formatting step
                workflow.steps[2].payload = {
                    'data': None,  # Will be filled by previous step
                    'query': query,
                    'source': source,
                    'user_context': user_context
                }
            
            # Execute the workflow
            final_workflow = await self.workflow_manager.execute_workflow(workflow_id)
            
            # Extract final response from the last step
            response_data = None
            if final_workflow.steps and final_workflow.steps[-1].result:
                response_data = final_workflow.steps[-1].result
            
            # Create result based on workflow outcome
            if final_workflow.status.value == 'completed':
                result_data = {
                    'response': response_data,
                    'workflow_id': final_workflow.workflow_id,
                    'workflow_type': final_workflow.workflow_type,
                    'steps_executed': len(final_workflow.get_completed_steps()),
                    'agents_involved': final_workflow.agents_involved,
                    'execution_time_ms': final_workflow.total_execution_time_ms,
                    'error_count': final_workflow.error_count,
                    'recovery_attempts': final_workflow.recovery_attempts
                }
                
                logger.info(f"Conversational workflow {workflow_id} completed successfully")
                
                return self._create_result(
                    task, TaskStatus.SUCCESS,
                    result=result_data
                )
            else:
                # Workflow failed
                raise AgentError(
                    self.agent_type, task.task_id,
                    f"Workflow failed: {final_workflow.last_error}"
                )
            
        except AgentError:
            raise  # Re-raise agent errors
        except Exception as e:
            logger.error(f"Conversational workflow {workflow_id} failed: [workflow_error]")
            raise AgentError(
                self.agent_type, task.task_id,
                f"Workflow execution failed: {type(e).__name__}"
            )
    
    async def _process_image_request(self, task: AgentTask) -> AgentResult:
        """
        Process image analysis requests using WorkflowManager.
        
        Uses the 'image_processing' template for structured execution.
        
        Args:
            task: Task containing image data
            
        Returns:
            AgentResult with enriched image analysis
        """
        workflow_id = f"img_{uuid.uuid4().hex[:8]}"
        logger.info(f"Processing image request with workflow {workflow_id}")
        
        try:
            payload = task.payload
            image_data = payload.get('image_data')
            image_url = payload.get('image_url') 
            source = payload.get('source', 'api')
            user_context = payload.get('user_context', {})
            
            if not image_data and not image_url:
                raise ValidationError(
                    self.agent_type, task.task_id,
                    "image", "Either image_data or image_url must be provided"
                )
            
            # Create workflow context
            workflow_context = {
                'image_data': image_data,
                'image_url': image_url,
                'source': source,
                'user_context': user_context,
                'orchestrator_task_id': task.task_id
            }
            
            # Create workflow from template
            workflow = await self.workflow_manager.create_workflow_from_template(
                template_id="image_processing",
                workflow_id=workflow_id,
                context=workflow_context
            )
            
            # Update step payloads with actual data
            if len(workflow.steps) >= 3:
                # Image processing step
                workflow.steps[0].payload = {
                    'image_path': payload.get('image_path'),  # Include image_path if provided
                    'image_data': image_data,
                    'image_url': image_url,
                    'analysis_type': 'poster_analysis'
                }
                
                # Entity enrichment step
                workflow.steps[1].payload = {
                    'extracted_data': None,  # Will be filled by previous step
                    'enrichment_level': user_context.get('enrichment_level', 'standard')
                }
                
                # Response formatting step
                workflow.steps[2].payload = {
                    'data': None,  # Will be filled by enrichment step
                    'original_image_data': None,  # Will be filled by image step
                    'source': source,
                    'user_context': user_context
                }
            
            # Execute the workflow
            final_workflow = await self.workflow_manager.execute_workflow(workflow_id)
            
            # Extract final response from the last step
            response_data = None
            if final_workflow.steps and final_workflow.steps[-1].result:
                response_data = final_workflow.steps[-1].result
            
            # Create result based on workflow outcome
            if final_workflow.status.value == 'completed':
                result_data = {
                    'response': response_data,
                    'workflow_id': final_workflow.workflow_id,
                    'workflow_type': final_workflow.workflow_type,
                    'steps_executed': len(final_workflow.get_completed_steps()),
                    'agents_involved': final_workflow.agents_involved,
                    'execution_time_ms': final_workflow.total_execution_time_ms,
                    'error_count': final_workflow.error_count,
                    'recovery_attempts': final_workflow.recovery_attempts
                }
                
                logger.info(f"Image processing workflow {workflow_id} completed successfully")
                
                return self._create_result(
                    task, TaskStatus.SUCCESS,
                    result=result_data
                )
            else:
                # Workflow failed
                raise AgentError(
                    self.agent_type, task.task_id,
                    f"Workflow failed: {final_workflow.last_error}"
                )
            
        except AgentError:
            raise  # Re-raise agent errors
        except Exception as e:
            logger.error(f"Image processing workflow {workflow_id} failed: [workflow_error]")
            raise AgentError(
                self.agent_type, task.task_id,
                f"Workflow execution failed: {type(e).__name__}"
            )
    
    async def _coordinate_workflows(self, task: AgentTask) -> AgentResult:
        """
        Coordinate complex multi-step workflows using WorkflowManager.
        
        This capability allows for custom workflow coordination beyond
        the standard conversational and image processing patterns.
        
        Args:
            task: Task containing workflow coordination instructions
            
        Returns:
            AgentResult with workflow coordination results
        """
        try:
            payload = task.payload
            workflow_type = payload.get('workflow_type', 'custom')
            template_id = payload.get('template_id')
            workflow_id = payload.get('workflow_id')
            context = payload.get('context', {})
            
            if template_id:
                # Create workflow from template
                workflow = await self.workflow_manager.create_workflow_from_template(
                    template_id=template_id,
                    workflow_id=workflow_id,
                    context=context
                )
                
                # Execute the workflow
                final_workflow = await self.workflow_manager.execute_workflow(workflow.workflow_id)
                
                # Return comprehensive results
                return self._create_result(
                    task, TaskStatus.SUCCESS,
                    result={
                        'workflow_id': final_workflow.workflow_id,
                        'workflow_type': final_workflow.workflow_type,
                        'status': final_workflow.status.value,
                        'progress': final_workflow.calculate_progress(),
                        'steps_completed': len(final_workflow.get_completed_steps()),
                        'steps_failed': len(final_workflow.get_failed_steps()),
                        'total_steps': len(final_workflow.steps),
                        'execution_time_ms': final_workflow.total_execution_time_ms,
                        'tokens_used': final_workflow.total_tokens_used,
                        'agents_involved': final_workflow.agents_involved,
                        'error_count': final_workflow.error_count,
                        'recovery_attempts': final_workflow.recovery_attempts
                    }
                )
            else:
                # Return available templates if no specific workflow requested
                templates = self.workflow_manager.get_available_templates()
                return self._create_result(
                    task, TaskStatus.SUCCESS,
                    result={
                        'message': 'Workflow coordination ready',
                        'available_templates': templates,
                        'workflow_metrics': self.workflow_manager.get_workflow_metrics()
                    }
                )
                
        except ValidationError as e:
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Workflow validation failed: {e}",
                error_type="ValidationError"
            )
        except Exception as e:
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Workflow coordination failed: {type(e).__name__}",
                error_type=type(e).__name__
            )
    
    async def _perform_health_check(self, task: AgentTask) -> AgentResult:
        """
        Perform comprehensive system health check.
        
        Args:
            task: Health check task
            
        Returns:
            AgentResult with system health status
        """
        try:
            health_data = {
                'orchestrator_status': 'healthy',
                'agents_initialized': self._agents_initialized,
                'circuit_breaker_status': 'closed' if not self._circuit_open else 'open',
                'registered_agents': self.registry.get_agent_count(),
                'healthy_agents': self.registry.get_healthy_agent_count(),
                'capability_coverage': self.registry.get_capability_coverage(),
                'metrics_summary': self._get_metrics_summary(),
                'timestamp': datetime.now().isoformat()
            }
            
            # Determine overall health
            if self._circuit_open or not self._agents_initialized:
                health_data['orchestrator_status'] = 'degraded'
            
            if self.registry.get_healthy_agent_count() == 0:
                health_data['orchestrator_status'] = 'unhealthy'
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result=health_data
            )
            
        except Exception as e:
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Health check failed: {type(e).__name__}",
                error_type=type(e).__name__
            )
    
    async def _get_metrics(self, task: AgentTask) -> AgentResult:
        """
        Get comprehensive orchestrator metrics.
        
        Args:
            task: Metrics request task
            
        Returns:
            AgentResult with detailed metrics
        """
        try:
            detailed_metrics = {
                'orchestrator_metrics': self._metrics.copy(),
                'agent_metrics': self.get_all_metrics(),
                'registry_metrics': {
                    'total_agents': self.registry.get_agent_count(),
                    'healthy_agents': self.registry.get_healthy_agent_count(),
                    'capability_coverage': self.registry.get_capability_coverage()
                },
                'cache_metrics': await self._get_cache_metrics(),
                'plan_executor_metrics': self.plan_executor.get_metrics() if self.plan_executor else None,
                'workflow_manager_metrics': self.workflow_manager.get_metrics() if self.workflow_manager else None,
                'timestamp': datetime.now().isoformat()
            }
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result=detailed_metrics
            )
            
        except Exception as e:
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Metrics collection failed: {type(e).__name__}",
                error_type=type(e).__name__
            )
    
    async def _initialize_phase1_agents(self) -> None:
        """
        Initialize and register all Phase 1 agents.
        
        Raises:
            ValidationError: If agent initialization fails
        """
        logger.info("Initializing Phase 1 agents")
        
        # Initialize agents in dependency order
        agents_to_register = [
            ("query_builder", QueryBuilderAgent),
            ("data_retrieval", DataRetrievalAgent), 
            ("response_formatter", LLMResponseFormatterAgent),
            ("image_processing", ImageProcessingAgent),
            ("enrichment_orchestrator", SmartEnrichmentOrchestratorAgent)
        ]
        
        initialization_errors = []
        
        for agent_name, agent_class in agents_to_register:
            try:
                logger.info(f"Initializing {agent_name} agent")
                
                # Handle agents that need project_id parameter
                if agent_name == "enrichment_orchestrator":
                    agent_instance = agent_class(project_id=self.project_id)
                else:
                    agent_instance = agent_class()
                
                # Initialize agent if it has an initialize method
                if hasattr(agent_instance, 'initialize'):
                    await agent_instance.initialize()
                
                # Register with registry
                await self.registry.register_agent(agent_instance, validate=True)
                
                logger.info(f"Successfully registered {agent_name} agent")
                
            except Exception as e:
                error_msg = f"Failed to initialize {agent_name}: {type(e).__name__}"
                logger.error(error_msg)
                initialization_errors.append(error_msg)
        
        if initialization_errors:
            raise ValidationError(
                self.agent_type, "initialization",
                "agent_registration", 
                f"Agent initialization failures: {'; '.join(initialization_errors)}"
            )
        
        logger.info(f"Successfully initialized {len(agents_to_register)} Phase 1 agents")
    
    async def _setup_static_workflows(self) -> None:
        """Set up predefined static workflow templates."""
        logger.info("Setting up static workflow templates")
        
        self._static_workflows = {
            WorkflowType.CONVERSATIONAL_QUERY: {
                'steps': [
                    {'agent_capability': 'build_query', 'timeout': 10.0},
                    {'agent_capability': 'retrieve_data', 'timeout': 15.0}, 
                    {'agent_capability': 'format_response', 'timeout': 10.0}
                ],
                'max_execution_time': 35.0,
                'required_capabilities': ['build_query', 'retrieve_data', 'format_response']
            },
            WorkflowType.IMAGE_PROCESSING: {
                'steps': [
                    {'agent_capability': 'process_image', 'timeout': 30.0},
                    {'agent_capability': 'enrich_entities', 'timeout': 45.0},
                    {'agent_capability': 'format_response', 'timeout': 10.0}
                ],
                'max_execution_time': 85.0,
                'required_capabilities': ['process_image', 'enrich_entities', 'format_response']
            }
        }
        
        logger.info(f"Set up {len(self._static_workflows)} static workflow templates")
    
    async def _validate_system_readiness(self) -> None:
        """
        Validate that the system has all required capabilities.
        
        Raises:
            ValidationError: If system is not ready
        """
        logger.info("Validating system readiness")
        
        # Check that all required capabilities are available
        all_capabilities = self.registry.get_capabilities()
        required_capabilities = {
            'build_query', 'retrieve_data', 'format_response',
            'process_image', 'enrich_entities'
        }
        
        missing_capabilities = required_capabilities - set(all_capabilities)
        if missing_capabilities:
            raise ValidationError(
                self.agent_type, "validation",
                "capabilities", 
                f"Missing required capabilities: {missing_capabilities}"
            )
        
        # Check that critical workflows have healthy agents
        for workflow_type, workflow_config in self._static_workflows.items():
            for capability in workflow_config['required_capabilities']:
                healthy_agents = self.registry.get_agents_by_capability(capability)
                if not healthy_agents:
                    raise ValidationError(
                        self.agent_type, "validation",
                        "agent_health",
                        f"No healthy agents available for capability: {capability}"
                    )
        
        logger.info("System readiness validation completed successfully")
    
    def _update_success_metrics(self, capability: str, execution_time_ms: float) -> None:
        """Update metrics for successful execution."""
        self._metrics['successful_requests'] += 1
        self._metrics['total_execution_time_ms'] += execution_time_ms
        
        # Update workflow-specific success rates
        if capability in self._metrics['workflow_success_rates']:
            current_rate = self._metrics['workflow_success_rates'][capability]
            self._metrics['workflow_success_rates'][capability] = current_rate * 0.9 + 0.1
        else:
            self._metrics['workflow_success_rates'][capability] = 1.0
        
        # Update average response time
        total_requests = self._metrics['successful_requests'] + self._metrics['failed_requests']
        if total_requests > 0:
            self._metrics['average_response_time_ms'] = (
                self._metrics['total_execution_time_ms'] / total_requests
            )
    
    def _update_error_metrics(self, capability: str, execution_time_ms: float) -> None:
        """Update metrics for failed execution."""
        self._metrics['failed_requests'] += 1
        self._metrics['error_count'] += 1
        self._metrics['total_execution_time_ms'] += execution_time_ms
        
        # Update workflow-specific success rates
        if capability in self._metrics['workflow_success_rates']:
            current_rate = self._metrics['workflow_success_rates'][capability]
            self._metrics['workflow_success_rates'][capability] = current_rate * 0.9
        else:
            self._metrics['workflow_success_rates'][capability] = 0.0
    
    def _get_metrics_summary(self) -> Dict[str, Any]:
        """Get a summary of key metrics."""
        total_requests = self._metrics['successful_requests'] + self._metrics['failed_requests']
        
        return {
            'total_requests': total_requests,
            'success_rate': (
                self._metrics['successful_requests'] / max(total_requests, 1)
            ),
            'average_response_time_ms': self._metrics['average_response_time_ms'],
            'error_count': self._metrics['error_count']
        }
    
    async def _get_cache_metrics(self) -> Dict[str, Any]:
        """Get cache performance metrics."""
        if not self.cache_manager:
            return {'cache_enabled': False}
        
        # Return basic cache metrics for now
        # Will be expanded with actual cache implementation
        return {
            'cache_enabled': True,
            'cache_hit_rate': self._metrics['cache_hit_rate']
        }
    
    def _should_reset_circuit(self) -> bool:
        """Check if circuit breaker should be reset."""
        if not self._circuit_reset_time:
            return False
        return time.time() >= self._circuit_reset_time
    
    def _reset_circuit(self) -> None:
        """Reset the circuit breaker."""
        self._circuit_open = False
        self._circuit_reset_time = None
        self._consecutive_errors = 0
        logger.info("Circuit breaker reset - system operational")
    
    def _open_circuit(self) -> None:
        """Open the circuit breaker."""
        self._circuit_open = True
        self._circuit_reset_time = time.time() + 60  # Reset after 60 seconds
        logger.warning(f"Circuit breaker opened after {self._consecutive_errors} consecutive errors")
    
    async def process_orchestrator_request(self, request: OrchestratorRequest) -> Dict[str, Any]:
        """
        Main entry point for external system requests.
        
        This method provides a high-level interface for processing requests
        from various sources (API, WhatsApp, CLI, etc.).
        
        Args:
            request: The orchestrator request to process
            
        Returns:
            Dictionary containing the processed response
        """
        start_time = time.time()
        
        try:
            logger.info(f"Processing orchestrator request {request.request_id} from {request.source}")
            
            # Map request type to capability
            capability_mapping = {
                RequestType.CONVERSATIONAL_QUERY: "process_conversational_request",
                RequestType.IMAGE_PROCESSING: "process_image_request",
                RequestType.ENRICHMENT_REQUEST: "coordinate_workflows"
            }
            
            capability = capability_mapping.get(request.request_type)
            if not capability:
                raise ValidationError(
                    self.agent_type, request.request_id,
                    "request_type", f"Unsupported request type: {request.request_type}"
                )
            
            # Create internal task
            task = AgentTask(
                task_id=request.request_id,
                capability=capability,
                payload=request.payload,
                context_limit=self.max_context_tokens,
                timeout_seconds=120.0  # 2 minute timeout for complex workflows
            )
            
            # Execute task
            result = await self.execute(task)
            
            # Format response
            execution_time = (time.time() - start_time) * 1000
            
            response = {
                'request_id': request.request_id,
                'status': result.status.value,
                'result': result.result,
                'error': result.error,
                'execution_time_ms': execution_time,
                'tokens_used': result.tokens_used,
                'timestamp': datetime.now().isoformat(),
                'orchestrator_id': self.agent_id
            }
            
            if result.status == TaskStatus.SUCCESS:
                logger.info(f"Successfully processed request {request.request_id} in {execution_time:.1f}ms")
            else:
                logger.error(f"Failed to process request {request.request_id}: {result.error}")
            
            return response
            
        except Exception as e:
            execution_time = (time.time() - start_time) * 1000
            logger.error(f"Error processing orchestrator request {request.request_id}: {type(e).__name__}: {str(e)}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            
            return {
                'request_id': request.request_id,
                'status': TaskStatus.FAILURE.value,
                'result': None,
                'error': f"Request processing failed: {type(e).__name__}: {str(e)}",
                'execution_time_ms': execution_time,
                'tokens_used': 0,
                'timestamp': datetime.now().isoformat(),
                'orchestrator_id': self.agent_id
            }
    
    async def _initialize_plan_executor(self) -> None:
        """Initialize the PlanExecutor for dynamic planning."""
        try:
            if self.openrouter_api_key:
                # Create OpenRouter client
                self._openrouter_client = OpenRouterClient(
                    api_key=self.openrouter_api_key,
                    model="anthropic/claude-3-haiku-20240307"  # Fast model for planning
                )
                
                # Initialize PlanExecutor
                self.plan_executor = PlanExecutor(
                    registry=self.registry,
                    openrouter_client=self._openrouter_client,
                    cache_manager=self.cache_manager,
                    max_concurrent_steps=3,
                    enable_caching=bool(self.cache_manager)
                )
                
                logger.info("✅ PlanExecutor initialized with dynamic AI planning")
            else:
                logger.warning("⚠️ OpenRouter API key not provided - dynamic planning disabled")
                
        except Exception as e:
            logger.error(f"Failed to initialize PlanExecutor: {e}")
            # Continue without dynamic planning
            self.plan_executor = None
            self._openrouter_client = None
    
    async def _execute_dynamic_plan(self, task: AgentTask) -> AgentResult:
        """
        Execute a dynamic plan using AI-powered planning.
        
        Args:
            task: Task containing the query and planning parameters
            
        Returns:
            AgentResult with plan execution results
        """
        if not self.plan_executor:
            return self._create_result(
                task, TaskStatus.FAILURE,
                error="Dynamic planning not available - PlanExecutor not initialized"
            )
        
        try:
            payload = task.payload
            query = payload.get('query', '')
            user_context = payload.get('user_context', {})
            max_steps = payload.get('max_steps', 8)
            
            # Input validation
            if not query:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="Query is required for dynamic planning"
                )
            
            logger.info(f"🎯 Executing dynamic plan for query: {query[:50]}...")
            
            # Generate the plan
            plan = await self.plan_executor.generate_plan(
                query=query,
                user_context=user_context,
                max_steps=max_steps
            )
            
            if not plan:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="Failed to generate execution plan"
                )
            
            # Execute the plan
            result = await self.plan_executor.execute_plan(plan, task.task_id)
            
            # Update metrics
            self._metrics['dynamic_workflows_executed'] += 1
            
            return result
            
        except Exception as e:
            logger.error(f"Dynamic plan execution failed: {e}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Dynamic planning failed: {e}",
                error_type="DynamicPlanningError"
            )
    
    def _should_use_dynamic_planning(self, query: str, user_context: Dict[str, Any] = None) -> bool:
        """
        Determine whether to use dynamic planning for a given query.
        
        Uses heuristics to decide between static workflows and dynamic planning.
        
        Args:
            query: The user query
            user_context: Optional user context
            
        Returns:
            True if dynamic planning should be used
        """
        if not self.plan_executor:
            return False
        
        user_context = user_context or {}
        
        # Check for explicit dynamic planning request
        if user_context.get('force_dynamic_planning', False):
            return True
        
        # Check for complex query indicators
        complex_indicators = [
            'compare', 'analyze', 'relationship', 'correlation',
            'multi-step', 'workflow', 'combine', 'aggregate',
            'custom', 'complex', 'advanced'
        ]
        
        query_lower = query.lower()
        if any(indicator in query_lower for indicator in complex_indicators):
            logger.info("🔍 Complex query detected, using dynamic planning")
            return True
        
        # Check query length (longer queries might need dynamic planning)
        if len(query.split()) > 15:
            logger.info("📝 Long query detected, considering dynamic planning")
            return True
        
        # Default to static workflows for common patterns
        return False
    
    async def shutdown(self) -> None:
        """
        Gracefully shutdown the orchestrator.
        
        This method ensures all ongoing workflows are completed and
        resources are properly released.
        """
        logger.info("Shutting down MasterOrchestrator")
        
        try:
            # Clean up PlanExecutor
            if self.plan_executor:
                await self.plan_executor.cleanup()
                
            # Clean up OpenRouter client
            if self._openrouter_client:
                # Close the client session properly
                await self._openrouter_client.close()
                self._openrouter_client = None
                
            # Clean up registered agents
            for agent_name in list(self.registry._agents.keys()):
                agent = self.registry._agents[agent_name]
                if hasattr(agent, 'cleanup'):
                    try:
                        await agent.cleanup()
                    except Exception as agent_error:
                        logger.warning(f"Error cleaning up agent {agent_name}: {agent_error}")
            
            # Complete any ongoing workflows
            if self.workflow_manager:
                # WorkflowManager cleanup will be handled by its own shutdown method
                pass
            
            # Log final metrics
            logger.info(f"Final orchestrator metrics: {self._get_metrics_summary()}")
            
            # Clear state
            self._agents_initialized = False
            self._static_workflows = {}
            self.plan_executor = None
            
            logger.info("MasterOrchestrator shutdown completed")
            
        except Exception as e:
            logger.error(f"Error during orchestrator shutdown: {e}")
            import traceback
            traceback.print_exc()