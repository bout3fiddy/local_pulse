# core/observability/metrics_implementation.py

"""
File: Metrics Implementation 
Purpose: Prometheus metrics collection for v4 architecture
Critical Components: MetricsCollector, metric decorators
Navigation: Metrics definitions, then collector, then decorators
Design Decisions:
  - Prometheus client for standard tooling
  - Pre-aggregation for efficiency
  - Support all v4 components
Dependencies: metrics_contract.py, prometheus_client
"""

import time
from functools import wraps
from typing import Optional, Callable
import asyncio

from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry
from core.observability.metrics_contract import MetricsCollectorInterface

class MetricsCollector:
    """
    Comprehensive metrics collection for v4 architecture.
    Tracks all components from ARCHITECTURE.md.
    """
    
    def __init__(self, registry: Optional[CollectorRegistry] = None):
        self.registry = registry or CollectorRegistry()
        
        # Request metrics
        self.request_total = Counter(
            'requests_total',
            'Total number of requests',
            ['method', 'endpoint', 'status'],
            registry=self.registry
        )
        
        self.request_duration = Histogram(
            'request_duration_seconds',
            'Request duration in seconds',
            ['method', 'endpoint'],
            registry=self.registry,
            buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0]
        )
        
        # Translation metrics (from ARCHITECTURE.md)
        self.translation_total = Counter(
            'translations_total',
            'Total translations',
            ['source_lang', 'target_lang', 'status'],
            registry=self.registry
        )
        
        self.translation_duration = Histogram(
            'translation_duration_ms',
            'Translation duration in milliseconds',
            ['source_lang', 'target_lang'],
            registry=self.registry
        )
        
        # Database metrics (Pinecone + Firestore)
        self.db_query_duration = Histogram(
            'db_query_duration_seconds',
            'Database query duration',
            ['database', 'operation'],
            registry=self.registry
        )
        
        # AI service metrics (OpenRouter/Gemini)
        self.ai_requests = Counter(
            'ai_requests_total',
            'Total AI service requests',
            ['service', 'model', 'status'],
            registry=self.registry
        )
        
        self.ai_cost = Counter(
            'ai_cost_usd_total',
            'Total AI cost in USD',
            ['service', 'model'],
            registry=self.registry
        )
        
        # Cache metrics (L1/L2/L3)
        self.cache_operations = Counter(
            'cache_operations_total',
            'Cache operations',
            ['level', 'operation', 'result'],
            registry=self.registry
        )
        
        # Enrichment metrics (Google KG, Places, Tavily)
        self.enrichment_requests = Counter(
            'enrichment_requests_total',
            'Enrichment service requests',
            ['service', 'entity_type', 'status'],
            registry=self.registry
        )
        
        self.enrichment_cost = Counter(
            'enrichment_cost_usd_total',
            'Enrichment service costs',
            ['service'],
            registry=self.registry
        )
        
        # Ingestion metrics (poster processing)
        self.ingestion_events = Counter(
            'ingestion_events_total',
            'Total events ingested',
            ['source', 'status'],
            registry=self.registry
        )
        
        # Worker pool metrics
        self.worker_queue_size = Gauge(
            'worker_queue_size',
            'Current worker queue size',
            registry=self.registry
        )
        
        self.worker_active = Gauge(
            'worker_active_count',
            'Active worker count',
            registry=self.registry
        )
        
        # Fast path classifier metrics
        self.classifier_decisions = Counter(
            'classifier_decisions_total',
            'Fast path classifier decisions',
            ['complexity', 'path'],
            registry=self.registry
        )
        
        # Circuit breaker states
        self.circuit_breaker_state = Gauge(
            'circuit_breaker_state',
            'Circuit breaker state (0=closed, 1=open, 2=half-open)',
            ['circuit_name'],
            registry=self.registry
        )
        
    def record_request(self, method: str, endpoint: str, status_code: int,
                      duration_seconds: float, correlation_id: str = ""):
        """Record HTTP request metrics."""
        status_class = f"{status_code // 100}xx"
        self.request_total.labels(method=method, endpoint=endpoint, 
                                 status=status_class).inc()
        self.request_duration.labels(method=method, 
                                    endpoint=endpoint).observe(duration_seconds)
    
    def record_translation(self, source_lang: str, target_lang: str,
                          duration_ms: float, success: bool,
                          correlation_id: str = ""):
        """Record translation shim metrics."""
        status = "success" if success else "error"
        self.translation_total.labels(source_lang=source_lang,
                                     target_lang=target_lang,
                                     status=status).inc()
        self.translation_duration.labels(source_lang=source_lang,
                                        target_lang=target_lang).observe(duration_ms)
    
    def record_database_query(self, database: str, operation: str,
                             duration_seconds: float, success: bool,
                             correlation_id: str = ""):
        """Record database query metrics (Pinecone/Firestore)."""
        self.db_query_duration.labels(database=database,
                                     operation=operation).observe(duration_seconds)
    
    def record_ai_request(self, service: str, model: str, tokens_used: int,
                         cost_usd: float, success: bool, correlation_id: str = ""):
        """Record AI service metrics."""
        status = "success" if success else "error"
        self.ai_requests.labels(service=service, model=model, status=status).inc()
        if success:
            self.ai_cost.labels(service=service, model=model).inc(cost_usd)
    
    def record_cache_operation(self, level: str, operation: str, hit: bool,
                              correlation_id: str = ""):
        """Record multi-level cache operation."""
        result = "hit" if hit else "miss"
        self.cache_operations.labels(level=level, operation=operation,
                                    result=result).inc()
    
    def record_enrichment(self, service: str, entity_type: str,
                         cost_usd: float, duration_ms: float,
                         success: bool, correlation_id: str = ""):
        """Record enrichment service metrics."""
        status = "success" if success else "error"
        self.enrichment_requests.labels(service=service, entity_type=entity_type,
                                       status=status).inc()
        if success and cost_usd > 0:
            self.enrichment_cost.labels(service=service).inc(cost_usd)
    
    def record_ingestion(self, source: str, event_count: int,
                        duration_ms: float, success: bool,
                        correlation_id: str = ""):
        """Record ingestion pipeline metrics."""
        status = "success" if success else "error"
        self.ingestion_events.labels(source=source, status=status).inc(event_count)
    
    def update_worker_pool(self, queue_size: int, active_workers: int):
        """Update worker pool metrics."""
        self.worker_queue_size.set(queue_size)
        self.worker_active.set(active_workers)
    
    def record_classifier_decision(self, complexity: str, path: str,
                                   correlation_id: str = ""):
        """Record fast path classifier decision."""
        self.classifier_decisions.labels(complexity=complexity, path=path).inc()

# Global metrics instance
metrics = MetricsCollector()
