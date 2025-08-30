"""
Prometheus metrics collection for monitoring and observability.
"""

import time
import json
from datetime import datetime
from typing import Dict, Any, Optional, List
from contextlib import contextmanager
from functools import wraps

try:
    from prometheus_client import (
        Counter, Histogram, Gauge, Info, 
        CollectorRegistry, generate_latest,
        start_http_server, CONTENT_TYPE_LATEST
    )
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    # Fallback no-op implementations
    class Counter:
        def __init__(self, *args, **kwargs): pass
        def inc(self, *args, **kwargs): pass
        def labels(self, *args, **kwargs): return self
    
    class Histogram:
        def __init__(self, *args, **kwargs): pass
        def observe(self, *args, **kwargs): pass
        def labels(self, *args, **kwargs): return self
        def time(self): return contextmanager(lambda: (yield))()
    
    class Gauge:
        def __init__(self, *args, **kwargs): pass
        def set(self, *args, **kwargs): pass
        def inc(self, *args, **kwargs): pass
        def dec(self, *args, **kwargs): pass
        def labels(self, *args, **kwargs): return self
    
    class Info:
        def __init__(self, *args, **kwargs): pass
        def info(self, *args, **kwargs): pass

from utils.logging_config import StructuredLogger


class MetricsCollector:
    """Centralized metrics collection for De Onderbuik v2."""
    
    def __init__(self, logger: StructuredLogger, registry: Optional[CollectorRegistry] = None):
        self.logger = logger
        self.registry = registry or CollectorRegistry()
        self.enabled = PROMETHEUS_AVAILABLE
        
        if not self.enabled:
            self.logger.logger.warning("Prometheus client not available. Metrics collection disabled.")
            return
        
        # Initialize all metrics
        self._init_cost_metrics()
        self._init_performance_metrics()
        self._init_llm_metrics()
        self._init_database_metrics()
        self._init_workflow_metrics()
        self._init_system_metrics()

    def _init_cost_metrics(self):
        """Initialize cost-related metrics."""
        self.cost_by_service = Counter(
            'api_cost_usd_total',
            'Total API cost in USD',
            ['service', 'operation'],
            registry=self.registry
        )
        
        self.request_cost = Histogram(
            'request_cost_usd',
            'Cost per request in USD',
            buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0],
            registry=self.registry
        )
        
        self.cost_threshold_violations = Counter(
            'cost_threshold_violations_total',
            'Number of cost threshold violations',
            ['threshold_name', 'service'],
            registry=self.registry
        )
        
        self.daily_cost_budget = Gauge(
            'daily_cost_budget_remaining_usd',
            'Remaining daily cost budget in USD',
            registry=self.registry
        )

    def _init_performance_metrics(self):
        """Initialize performance metrics."""
        self.api_latency = Histogram(
            'api_request_duration_seconds',
            'API request latency in seconds',
            ['service', 'operation', 'status'],
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0],
            registry=self.registry
        )
        
        self.workflow_duration = Histogram(
            'workflow_duration_seconds',
            'Workflow execution time in seconds',
            ['workflow_name', 'status'],
            buckets=[1.0, 5.0, 10.0, 30.0, 60.0, 300.0, 600.0],
            registry=self.registry
        )
        
        self.concurrent_requests = Gauge(
            'concurrent_requests_active',
            'Number of active concurrent requests',
            registry=self.registry
        )

    def _init_llm_metrics(self):
        """Initialize LLM-specific metrics."""
        self.token_usage = Counter(
            'llm_tokens_total',
            'Total LLM tokens used',
            ['model', 'token_type', 'request_type'],  # token_type: input/output
            registry=self.registry
        )
        
        self.llm_requests = Counter(
            'llm_requests_total',
            'Total LLM requests',
            ['model', 'status', 'request_type'],
            registry=self.registry
        )
        
        self.prompt_cache_hits = Counter(
            'prompt_cache_hits_total',
            'Number of prompt cache hits',
            ['model', 'cache_type'],
            registry=self.registry
        )
        
        self.llm_error_rate = Gauge(
            'llm_error_rate_percent',
            'LLM error rate as percentage',
            ['model'],
            registry=self.registry
        )

    def _init_database_metrics(self):
        """Initialize database metrics."""
        self.firestore_operations = Counter(
            'firestore_operations_total',
            'Total Firestore operations',
            ['collection', 'operation', 'status'],  # operation: read/write/delete/query
            registry=self.registry
        )
        
        self.firestore_latency = Histogram(
            'firestore_operation_duration_seconds',
            'Firestore operation latency',
            ['collection', 'operation'],
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0],
            registry=self.registry
        )
        
        self.vector_search_operations = Counter(
            'vector_search_operations_total',
            'Vector search operations',
            ['operation', 'status'],
            registry=self.registry
        )
        
        self.cache_hit_rate = Gauge(
            'cache_hit_rate_percent',
            'Cache hit rate as percentage',
            ['cache_type'],
            registry=self.registry
        )

    def _init_workflow_metrics(self):
        """Initialize workflow metrics."""
        self.workflow_executions = Counter(
            'workflow_executions_total',
            'Total workflow executions',
            ['workflow_name', 'status', 'trigger_type'],
            registry=self.registry
        )
        
        self.workflow_step_duration = Histogram(
            'workflow_step_duration_seconds',
            'Individual workflow step duration',
            ['workflow_name', 'step_name', 'status'],
            buckets=[0.1, 0.5, 1.0, 5.0, 10.0, 30.0],
            registry=self.registry
        )
        
        self.duplicate_detection_rate = Gauge(
            'duplicate_detection_rate_percent',
            'Percentage of images detected as duplicates',
            registry=self.registry
        )
        
        self.enrichment_success_rate = Gauge(
            'enrichment_success_rate_percent',
            'Enrichment success rate as percentage',
            ['enrichment_type'],
            registry=self.registry
        )

    def _init_system_metrics(self):
        """Initialize system-level metrics."""
        self.system_info = Info(
            'de_onderbuik_system_info',
            'System information',
            registry=self.registry
        )
        
        self.active_sessions = Gauge(
            'active_sessions_total',
            'Number of active user sessions',
            registry=self.registry
        )
        
        self.memory_usage = Gauge(
            'memory_usage_bytes',
            'Memory usage in bytes',
            ['type'],  # type: rss, vms, etc.
            registry=self.registry
        )

    # Metric recording methods
    def record_api_cost(self, service: str, operation: str, cost_usd: float, request_id: str):
        """Record API cost."""
        if not self.enabled:
            return
            
        self.cost_by_service.labels(service=service, operation=operation).inc(cost_usd)
        self.request_cost.observe(cost_usd)
        
        self.logger.logger.debug(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "metric_recorded",
            "metric": "api_cost",
            "service": service,
            "operation": operation,
            "cost_usd": cost_usd,
            "request_id": request_id
        }))

    def record_api_latency(self, service: str, operation: str, duration_seconds: float, status: str = "success"):
        """Record API latency."""
        if not self.enabled:
            return
            
        self.api_latency.labels(service=service, operation=operation, status=status).observe(duration_seconds)

    def record_llm_usage(self, model: str, input_tokens: int, output_tokens: int, 
                        request_type: str = "chat", status: str = "success"):
        """Record LLM token usage."""
        if not self.enabled:
            return
            
        self.token_usage.labels(model=model, token_type="input", request_type=request_type).inc(input_tokens)
        self.token_usage.labels(model=model, token_type="output", request_type=request_type).inc(output_tokens)
        self.llm_requests.labels(model=model, status=status, request_type=request_type).inc()

    def record_workflow_execution(self, workflow_name: str, duration_seconds: float, 
                                 status: str = "success", trigger_type: str = "manual"):
        """Record workflow execution."""
        if not self.enabled:
            return
            
        self.workflow_executions.labels(
            workflow_name=workflow_name, 
            status=status, 
            trigger_type=trigger_type
        ).inc()
        
        self.workflow_duration.labels(workflow_name=workflow_name, status=status).observe(duration_seconds)

    def record_workflow_step(self, workflow_name: str, step_name: str, 
                           duration_seconds: float, status: str = "success"):
        """Record individual workflow step execution."""
        if not self.enabled:
            return
            
        self.workflow_step_duration.labels(
            workflow_name=workflow_name,
            step_name=step_name,
            status=status
        ).observe(duration_seconds)

    def record_firestore_operation(self, collection: str, operation: str, 
                                  duration_seconds: float, status: str = "success"):
        """Record Firestore operation."""
        if not self.enabled:
            return
            
        self.firestore_operations.labels(
            collection=collection,
            operation=operation,
            status=status
        ).inc()
        
        self.firestore_latency.labels(collection=collection, operation=operation).observe(duration_seconds)

    def record_duplicate_detection(self, total_images: int, duplicates_found: int):
        """Record duplicate detection statistics."""
        if not self.enabled:
            return
            
        if total_images > 0:
            rate = (duplicates_found / total_images) * 100
            self.duplicate_detection_rate.set(rate)

    def record_cache_hit_rate(self, cache_type: str, hits: int, total: int):
        """Record cache hit rate."""
        if not self.enabled:
            return
            
        if total > 0:
            rate = (hits / total) * 100
            self.cache_hit_rate.labels(cache_type=cache_type).set(rate)

    def record_cost_threshold_violation(self, threshold_name: str, service: Optional[str] = None):
        """Record cost threshold violation."""
        if not self.enabled:
            return
            
        self.cost_threshold_violations.labels(
            threshold_name=threshold_name,
            service=service or "all"
        ).inc()

    def update_concurrent_requests(self, count: int):
        """Update concurrent request count."""
        if not self.enabled:
            return
            
        self.concurrent_requests.set(count)

    def update_daily_budget_remaining(self, remaining_usd: float):
        """Update remaining daily budget."""
        if not self.enabled:
            return
            
        self.daily_cost_budget.set(remaining_usd)

    # Context managers and decorators
    @contextmanager
    def time_api_call(self, service: str, operation: str):
        """Context manager to time API calls."""
        if not self.enabled:
            yield
            return
            
        start_time = time.time()
        status = "success"
        try:
            yield
        except Exception:
            status = "error"
            raise
        finally:
            duration = time.time() - start_time
            self.record_api_latency(service, operation, duration, status)

    @contextmanager
    def time_workflow(self, workflow_name: str, trigger_type: str = "manual"):
        """Context manager to time workflow execution."""
        if not self.enabled:
            yield
            return
            
        start_time = time.time()
        status = "success"
        try:
            yield
        except Exception:
            status = "error"
            raise
        finally:
            duration = time.time() - start_time
            self.record_workflow_execution(workflow_name, duration, status, trigger_type)

    def track_request_cost(self, func):
        """Decorator to track request costs."""
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # This would integrate with cost tracker
            # Implementation depends on how cost tracker is passed
            return await func(*args, **kwargs)
        return wrapper

    # Export and health methods
    def get_metrics(self) -> str:
        """Get metrics in Prometheus format."""
        if not self.enabled:
            return "# Prometheus metrics not available\n"
            
        return generate_latest(self.registry).decode('utf-8')

    def start_metrics_server(self, port: int = 8001):
        """Start Prometheus metrics HTTP server."""
        if not self.enabled:
            self.logger.logger.warning("Cannot start metrics server: Prometheus not available")
            return
            
        start_http_server(port, registry=self.registry)
        self.logger.logger.info(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "metrics_server_started",
            "port": port
        }))

    def set_system_info(self, version: str, environment: str, deployment_type: str):
        """Set system information."""
        if not self.enabled:
            return
            
        self.system_info.info({
            'version': version,
            'environment': environment,
            'deployment_type': deployment_type,
            'prometheus_enabled': 'true'
        })

    def health_check(self) -> Dict[str, Any]:
        """Health check for metrics system."""
        return {
            "metrics_enabled": self.enabled,
            "prometheus_available": PROMETHEUS_AVAILABLE,
            "registry_collectors": len(self.registry._collector_to_names) if self.enabled else 0
        }


# Global metrics instance
_metrics_collector: Optional[MetricsCollector] = None


def initialize_metrics(logger: StructuredLogger, registry: Optional[CollectorRegistry] = None) -> MetricsCollector:
    """Initialize global metrics collector."""
    global _metrics_collector
    _metrics_collector = MetricsCollector(logger, registry)
    return _metrics_collector


def get_metrics_collector() -> Optional[MetricsCollector]:
    """Get global metrics collector instance."""
    return _metrics_collector


# Convenience functions
def record_cost(service: str, operation: str, cost_usd: float, request_id: str):
    """Record cost using global metrics collector."""
    if _metrics_collector:
        _metrics_collector.record_api_cost(service, operation, cost_usd, request_id)


def record_latency(service: str, operation: str, duration_seconds: float, status: str = "success"):
    """Record latency using global metrics collector."""
    if _metrics_collector:
        _metrics_collector.record_api_latency(service, operation, duration_seconds, status)


def time_operation(service: str, operation: str):
    """Time operation using global metrics collector."""
    if _metrics_collector:
        return _metrics_collector.time_api_call(service, operation)
    else:
        return contextmanager(lambda: (yield))()
