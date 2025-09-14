"""
Tool Executor - Execution Node with Retry Policies

Purpose:
    Executes tools with retry policies and timeout protection.
    Handles tool orchestration without managing memory (mem0 handles that).

Critical Components:
    - ToolExecutor: Main execution with retries
    - RetryPolicy: Configurable retry strategies
    - Timeout handling: Prevents hanging operations
    - Error recovery: Graceful degradation

Navigation Guide:
    1. Start with execute() for single tool execution
    2. See _execute_with_retry() for retry logic
    3. Check timeout handling in _execute_tool()
    4. Review error handling patterns

Design Decisions:
    - Tools focus on execution, not memory
    - mem0 handles all memory persistence
    - Retry policies for resilience
    - Timeout protection for reliability

Dependencies:
    - Used by: ConversationOrchestrator
    - Depends on: Tool registry, asyncio
    - External: Tool-specific APIs

Example Usage:
    executor = ToolExecutor(tool_registry)
    result = await executor.execute(state)
    # Returns execution result with error handling

Performance Notes:
    - Tool execution time varies by tool
    - Timeout default: 30 seconds
    - Retry delays: exponential backoff
"""

import asyncio
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
import logging

from ..state import AppState
from ...contracts.orchestration import ExecutionEngine, ExecutionResult, AgentMetadata, AgentType, ExecutionStrategy
from ...contracts.tools import ToolResult
from ...observability.structured_logger import get_logger


class RetryPolicy:
    """Configurable retry policy for tool execution."""
    
    def __init__(self,
                 max_attempts: int = 3,
                 initial_interval: float = 1.0,
                 backoff_factor: float = 2.0,
                 max_interval: float = 10.0,
                 retry_on: Tuple[type, ...] = (ConnectionError, TimeoutError)):
        """
        Initialize retry policy.
        
        @param max_attempts: Maximum number of retry attempts
        @type max_attempts: int
        @param initial_interval: Initial retry delay in seconds
        @type initial_interval: float
        @param backoff_factor: Exponential backoff multiplier
        @type backoff_factor: float
        @param max_interval: Maximum retry delay in seconds
        @type max_interval: float
        @param retry_on: Exception types that trigger retries
        @type retry_on: Tuple[type, ...]
        """
        self.max_attempts = max_attempts
        self.initial_interval = initial_interval
        self.backoff_factor = backoff_factor
        self.max_interval = max_interval
        self.retry_on = retry_on

    def should_retry(self, exception: Exception, attempt: int) -> bool:
        """
        Determine if we should retry on this exception.
        
        @param exception: The exception that occurred
        @type exception: Exception
        @param attempt: Current attempt number (1-based)
        @type attempt: int
        @return: True if we should retry
        @rtype: bool
        """
        if attempt >= self.max_attempts:
            return False
        return isinstance(exception, self.retry_on)

    def get_delay(self, attempt: int) -> float:
        """
        Calculate delay before next retry.
        
        @param attempt: Current attempt number (1-based)
        @type attempt: int
        @return: Delay in seconds
        @rtype: float
        """
        delay = self.initial_interval * (self.backoff_factor ** (attempt - 1))
        return min(delay, self.max_interval)


class ToolExecutor(ExecutionEngine):
    """Executes tools with retry policies and parallelism."""

    # Agent metadata following contract
    metadata = AgentMetadata(
        agent_type=AgentType.EXECUTION,
        avg_latency_ms=200,
        supports_streaming=False,
        supports_parallel=True,
        requires_memory=False,
        dependencies=["tool_registry"]
    )

    def __init__(self, tool_registry):
        """
        Initialize with registry and retry configuration.
        
        @param tool_registry: Registry of available tools
        @type tool_registry: ToolRegistry
        """
        self.registry = tool_registry
        self.logger = get_logger(__name__)

        # Configure retry policies for different scenarios
        self.network_retry = RetryPolicy(
            max_attempts=3,
            initial_interval=1.0,
            backoff_factor=2.0,
            max_interval=10.0,
            retry_on=(ConnectionError, TimeoutError, OSError)
        )

        self.api_retry = RetryPolicy(
            max_attempts=2,
            initial_interval=0.5,
            backoff_factor=1.5,
            retry_on=(ValueError, RuntimeError)  # API errors
        )

    async def execute(self, state: Dict[str, Any]) -> ExecutionResult:
        """
        Execute single tool with retry policy.

        Automatically retries on configured errors.
        
        @param state: Current conversation state
        @type state: Dict[str, Any]
        @return: Execution result with metadata
        @rtype: ExecutionResult
        """
        tool_name = state.get('selected_tool')
        params = state.get('tool_params', {})

        if not tool_name:
            return ExecutionResult(
                success=False,
                errors=[{
                    "type": "missing_tool",
                    "message": "No tool selected for execution",
                    "timestamp": datetime.now().isoformat()
                }]
            )

        # Get tool from registry
        tool = self.registry.get(tool_name)
        if not tool:
            return ExecutionResult(
                success=False,
                errors=[{
                    "type": "tool_not_found", 
                    "message": f"Tool '{tool_name}' not found in registry",
                    "timestamp": datetime.now().isoformat()
                }]
            )

        start_time = datetime.now()
        
        try:
            # Execute with retry policy
            result = await self._execute_with_retry(tool, params)

            processing_time = int((datetime.now() - start_time).total_seconds() * 1000)
            
            self.logger.info(
                f"Tool execution completed",
                extra={
                    "tool": tool_name,
                    "processing_time_ms": processing_time,
                    "success": True
                }
            )

            # Convert result to ToolResult if needed
            tool_result = result if isinstance(result, ToolResult) else ToolResult(
                success=True,
                data=result,
                processing_time_ms=processing_time
            )
            
            return ExecutionResult(
                success=True,
                results=[tool_result],
                processing_time_ms=processing_time,
                metadata={"selected_tool": tool_name}
            )

        except Exception as e:
            processing_time = int((datetime.now() - start_time).total_seconds() * 1000)
            
            self.logger.error(
                f"Tool execution failed",
                extra={
                    "tool": tool_name,
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_time_ms": processing_time
                },
                exc_info=True
            )
            
            return ExecutionResult(
                success=False,
                errors=[{
                    "type": "execution_error",
                    "tool": tool_name,
                    "message": str(e),
                    "error_type": type(e).__name__,
                    "timestamp": datetime.now().isoformat()
                }],
                processing_time_ms=processing_time,
                metadata={"fallback_used": True}
            )

    async def _execute_with_retry(self, tool, params: Dict) -> Dict:
        """
        Execute tool with retry logic.
        
        @param tool: Tool instance to execute
        @type tool: Any
        @param params: Tool parameters
        @type params: Dict
        @return: Tool execution result
        @rtype: Dict
        """
        # Choose retry policy based on tool type
        retry_policy = self.network_retry  # Default to network retry
        
        # Could customize retry policy based on tool characteristics
        if hasattr(tool, 'metadata') and tool.metadata.get('requires_auth'):
            retry_policy = self.api_retry

        last_exception = None
        
        for attempt in range(1, retry_policy.max_attempts + 1):
            try:
                self.logger.debug(
                    f"Tool execution attempt {attempt}",
                    extra={"tool": getattr(tool, 'name', 'unknown'), "attempt": attempt}
                )
                
                result = await self._execute_tool(tool, params)
                
                if attempt > 1:
                    self.logger.info(
                        f"Tool execution succeeded on retry",
                        extra={"tool": getattr(tool, 'name', 'unknown'), "attempt": attempt}
                    )
                
                return result
                
            except Exception as e:
                last_exception = e
                
                if not retry_policy.should_retry(e, attempt):
                    break
                    
                delay = retry_policy.get_delay(attempt)
                
                self.logger.warning(
                    f"Tool execution failed, retrying in {delay}s",
                    extra={
                        "tool": getattr(tool, 'name', 'unknown'),
                        "attempt": attempt,
                        "error": str(e),
                        "delay": delay
                    }
                )
                
                await asyncio.sleep(delay)
        
        # All retries exhausted
        raise last_exception

    async def _execute_tool(self, tool, params: Dict) -> Dict:
        """
        Execute tool with timeout.
        
        @param tool: Tool instance to execute
        @type tool: Any
        @param params: Tool parameters
        @type params: Dict
        @return: Tool execution result
        @rtype: Dict
        """
        # Apply timeout
        timeout = params.pop('timeout', 30.0)

        try:
            # Execute tool with timeout protection
            result = await asyncio.wait_for(
                self._call_tool(tool, params),
                timeout=timeout
            )
            return result
            
        except asyncio.TimeoutError:
            raise TimeoutError(f"Tool execution exceeded {timeout}s timeout")

    async def _call_tool(self, tool, params: Dict) -> Dict:
        """
        Call tool with proper parameter handling.
        
        @param tool: Tool instance to execute
        @type tool: Any
        @param params: Tool parameters
        @type params: Dict
        @return: Tool execution result
        @rtype: Dict
        """
        # Check if tool has async run method
        if hasattr(tool, 'run'):
            if asyncio.iscoroutinefunction(tool.run):
                return await tool.run(**params)
            else:
                # Synchronous tool - run in thread pool
                return await asyncio.get_event_loop().run_in_executor(
                    None, lambda: tool.run(**params)
                )
        else:
            raise AttributeError(f"Tool {getattr(tool, 'name', 'unknown')} has no 'run' method")

    async def execute_parallel(self, state: Dict[str, Any], entities: List[Dict]) -> ExecutionResult:
        """
        Execute multiple tools in parallel for entity processing.

        Example: Enrich multiple entities simultaneously.

        @param state: Current conversation state
        @type state: Dict[str, Any]
        @param entities: List of entities to process
        @type entities: List[Dict]
        @return: Parallel execution result
        @rtype: ExecutionResult
        """
        if not entities:
            return ExecutionResult(
                success=True,
                results=[],
                parallel_count=0,
                metadata={"reason": "no_entities"}
            )

        # Create parallel tasks
        tasks = []
        for entity in entities:
            # Create a modified state for this entity
            entity_state = state.copy()
            entity_state.update({
                "selected_tool": "enrichment_tool",
                "tool_params": {
                    "entity_type": entity.get('type', 'unknown'),
                    "entity_data": entity,
                    "user_preferences": state.get('user_preferences', {}),
                    "budget_usd": 0.01  # Per-entity budget
                }
            })
            
            tasks.append(self.execute(entity_state))

        # Execute all tasks in parallel
        try:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Process results and handle exceptions
            processed_results = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    self.logger.error(
                        f"Parallel execution failed for entity {i}",
                        extra={"entity": entities[i], "error": str(result)},
                        exc_info=True
                    )
                    processed_results.append({
                        "errors": [{
                            "type": "parallel_execution_error",
                            "entity_index": i,
                            "message": str(result),
                            "timestamp": datetime.now().isoformat()
                        }]
                    })
                else:
                    processed_results.append(result)
            
            # Convert results to ToolResults and create ExecutionResult
            tool_results = []
            all_errors = []
            
            for result in processed_results:
                if isinstance(result, dict):
                    if result.get("success", True) and "tool_results" in result:
                        # Extract tool results
                        for tr in result["tool_results"]:
                            if isinstance(tr, ToolResult):
                                tool_results.append(tr)
                            else:
                                tool_results.append(ToolResult(success=True, data=tr))
                    elif "errors" in result:
                        all_errors.extend(result["errors"])
            
            return ExecutionResult(
                success=len(all_errors) == 0,
                results=tool_results,
                errors=all_errors,
                parallel_count=len(entities),
                metadata={"entities_processed": len(entities)}
            )
            
        except Exception as e:
            self.logger.error(
                f"Parallel execution coordination failed: {e}",
                extra={"entity_count": len(entities)},
                exc_info=True
            )
            return ExecutionResult(
                success=False,
                errors=[{
                    "type": "parallel_coordination_error",
                    "message": str(e),
                    "timestamp": datetime.now().isoformat()
                }],
                parallel_count=len(entities)
            )

    def get_execution_strategy(self) -> ExecutionStrategy:
        """
        Get the execution strategy used by this engine.
        
        @return: Execution strategy type
        @rtype: ExecutionStrategy
        """
        return ExecutionStrategy.ADAPTIVE  # Supports both sequential and parallel

    def is_healthy(self) -> bool:
        """
        Check if the execution engine is healthy.
        
        @return: True if engine is operational
        @rtype: bool
        """
        return self.registry is not None and len(self.registry) > 0
