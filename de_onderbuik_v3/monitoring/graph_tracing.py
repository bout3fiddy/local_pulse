"""
Graph tracing with LangSmith integration.

This module provides observability for LangGraph workflows
using LangSmith for tracing and monitoring.
"""

import os
import logging
from typing import Optional, Dict, Any, Callable
from datetime import datetime
from functools import wraps
import time

from langsmith import Client
from langsmith.run_trees import RunTree

logger = logging.getLogger(__name__)


class GraphTracer:
    """
    Tracer for LangGraph execution with LangSmith integration.
    
    Provides detailed tracing of graph execution including node
    transitions, state changes, and performance metrics.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the graph tracer.
        
        @param api_key: LangSmith API key (uses env var if not provided)
        @type api_key: Optional[str]
        """
        self.api_key = api_key or os.getenv("LANGSMITH_API_KEY")
        self.client = None
        self.enabled = False
        
        if self.api_key:
            try:
                self.client = Client(api_key=self.api_key)
                self.enabled = True
                logger.info("LangSmith tracing enabled")
            except Exception as e:
                logger.warning(f"Failed to initialize LangSmith client: {e}")
                self.enabled = False
        else:
            logger.info("LangSmith API key not found, tracing disabled")
    
    def trace_node(
        self,
        node_name: str,
        state: Dict[str, Any],
        parent_run: Optional[RunTree] = None
    ) -> Optional[RunTree]:
        """
        Create a trace for a graph node execution.
        
        @param node_name: Name of the node being executed
        @type node_name: str
        @param state: Current graph state
        @type state: Dict[str, Any]
        @param parent_run: Parent run tree for nested tracing
        @type parent_run: Optional[RunTree]
        @return: Run tree for this node
        @rtype: Optional[RunTree]
        """
        if not self.enabled:
            return None
        
        try:
            # Create run tree for node
            run = RunTree(
                name=f"Node: {node_name}",
                run_type="chain",
                inputs={"state": self._sanitize_state(state)},
                parent_run=parent_run,
                client=self.client
            )
            
            return run
            
        except Exception as e:
            logger.error(f"Error creating trace for node {node_name}: {e}")
            return None
    
    def trace_graph(
        self,
        graph_name: str,
        initial_state: Dict[str, Any]
    ) -> Optional[RunTree]:
        """
        Create a trace for complete graph execution.
        
        @param graph_name: Name of the graph
        @type graph_name: str
        @param initial_state: Initial state for graph
        @type initial_state: Dict[str, Any]
        @return: Root run tree
        @rtype: Optional[RunTree]
        """
        if not self.enabled:
            return None
        
        try:
            # Create root run tree
            run = RunTree(
                name=f"Graph: {graph_name}",
                run_type="chain",
                inputs={"initial_state": self._sanitize_state(initial_state)},
                project_name="de-onderbuik-v3",
                client=self.client
            )
            
            return run
            
        except Exception as e:
            logger.error(f"Error creating trace for graph {graph_name}: {e}")
            return None
    
    def end_trace(
        self,
        run: Optional[RunTree],
        outputs: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ) -> None:
        """
        End a trace with outputs or error.
        
        @param run: Run tree to end
        @type run: Optional[RunTree]
        @param outputs: Output data
        @type outputs: Optional[Dict[str, Any]]
        @param error: Error message if failed
        @type error: Optional[str]
        """
        if not run:
            return
        
        try:
            if error:
                run.end(error=error)
            else:
                run.end(outputs=self._sanitize_state(outputs or {}))
            
            # Post to LangSmith
            run.post()
            
        except Exception as e:
            logger.error(f"Error ending trace: {e}")
    
    def _sanitize_state(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize state for tracing (remove sensitive/large data).
        
        @param state: State to sanitize
        @type state: Dict[str, Any]
        @return: Sanitized state
        @rtype: Dict[str, Any]
        """
        sanitized = {}
        
        for key, value in state.items():
            # Skip large binary data
            if key == "image_bytes":
                sanitized[key] = f"<binary data: {len(value)} bytes>"
            # Skip embeddings (too large)
            elif key == "embeddings" and isinstance(value, list):
                sanitized[key] = f"<embeddings: {len(value)} dimensions>"
            # Include other fields
            else:
                sanitized[key] = value
        
        return sanitized


def trace_graph_execution(tracer: Optional[GraphTracer] = None):
    """
    Decorator for tracing graph execution.
    
    @param tracer: Graph tracer instance
    @type tracer: Optional[GraphTracer]
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Get or create tracer
            _tracer = tracer or GraphTracer()
            
            # Extract graph name from function
            graph_name = func.__name__
            
            # Start trace
            run = None
            if _tracer.enabled:
                # Try to extract initial state from kwargs
                initial_state = kwargs.get("initial_state", {})
                run = _tracer.trace_graph(graph_name, initial_state)
            
            start_time = time.time()
            error = None
            result = None
            
            try:
                # Execute function
                result = await func(*args, **kwargs)
                return result
                
            except Exception as e:
                error = str(e)
                raise
                
            finally:
                # End trace
                if run:
                    execution_time = time.time() - start_time
                    outputs = {
                        "result": result,
                        "execution_time_seconds": execution_time
                    }
                    _tracer.end_trace(run, outputs=outputs, error=error)
        
        return wrapper
    return decorator


class MetricsTracer:
    """
    Simple metrics collection for graph execution.
    
    Collects basic metrics without external dependencies.
    """
    
    def __init__(self):
        """Initialize metrics storage."""
        self.metrics = {
            "node_executions": {},
            "node_durations": {},
            "graph_executions": 0,
            "graph_errors": 0,
            "total_processing_time": 0.0
        }
    
    def record_node_execution(
        self,
        node_name: str,
        duration_ms: float,
        success: bool = True
    ) -> None:
        """
        Record node execution metrics.
        
        @param node_name: Name of the node
        @type node_name: str
        @param duration_ms: Execution duration in milliseconds
        @type duration_ms: float
        @param success: Whether execution succeeded
        @type success: bool
        """
        # Update execution count
        if node_name not in self.metrics["node_executions"]:
            self.metrics["node_executions"][node_name] = {"success": 0, "failure": 0}
        
        if success:
            self.metrics["node_executions"][node_name]["success"] += 1
        else:
            self.metrics["node_executions"][node_name]["failure"] += 1
        
        # Update duration stats
        if node_name not in self.metrics["node_durations"]:
            self.metrics["node_durations"][node_name] = []
        
        self.metrics["node_durations"][node_name].append(duration_ms)
    
    def record_graph_execution(
        self,
        duration_ms: float,
        success: bool = True
    ) -> None:
        """
        Record graph execution metrics.
        
        @param duration_ms: Execution duration in milliseconds
        @type duration_ms: float
        @param success: Whether execution succeeded
        @type success: bool
        """
        self.metrics["graph_executions"] += 1
        
        if not success:
            self.metrics["graph_errors"] += 1
        
        self.metrics["total_processing_time"] += duration_ms / 1000.0  # Convert to seconds
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        Get current metrics.
        
        @return: Current metrics
        @rtype: Dict[str, Any]
        """
        # Calculate averages
        node_avg_durations = {}
        for node, durations in self.metrics["node_durations"].items():
            if durations:
                node_avg_durations[node] = sum(durations) / len(durations)
        
        return {
            "node_executions": self.metrics["node_executions"],
            "node_avg_durations_ms": node_avg_durations,
            "graph_executions": self.metrics["graph_executions"],
            "graph_errors": self.metrics["graph_errors"],
            "total_processing_time_seconds": self.metrics["total_processing_time"],
            "error_rate": (
                self.metrics["graph_errors"] / self.metrics["graph_executions"]
                if self.metrics["graph_executions"] > 0 else 0
            )
        }


# Global metrics instance
_metrics_tracer = MetricsTracer()


def get_metrics_tracer() -> MetricsTracer:
    """Get global metrics tracer instance."""
    return _metrics_tracer
