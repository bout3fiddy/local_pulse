"""
Prometheus metrics exporter for cache monitoring.

This module provides optional Prometheus integration for cache metrics,
allowing integration with existing monitoring and alerting infrastructure.

Key Features:
- Prometheus metrics export
- Standard metric types (Counter, Histogram, Gauge)
- Automatic metric registration
- Configurable metric labels
- Error handling for optional dependency

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, Optional

import structlog

logger = structlog.get_logger(__name__)

# Optional Prometheus dependency
try:
    from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    Counter = Histogram = Gauge = CollectorRegistry = generate_latest = None


class PrometheusExporter:
    """
    Prometheus metrics exporter for cache monitoring.
    
    This class exports cache metrics to Prometheus format when the
    prometheus_client library is available. Gracefully degrades if not available.
    """
    
    def __init__(self):
        """Initialize Prometheus metrics exporter."""
        if not PROMETHEUS_AVAILABLE:
            raise ImportError(
                "prometheus_client not available. Install with: pip install prometheus-client"
            )
        
        self.registry = CollectorRegistry()
        self.metrics = {}
        
        self.logger = logger.bind(service="prometheus_exporter")
        
        # Initialize cache metrics
        self._setup_cache_metrics()
    
    def _setup_cache_metrics(self):
        """Setup Prometheus metrics for cache monitoring."""
        try:
            # Cache hit/miss counters
            self.metrics['cache_hits'] = Counter(
                'cache_hits_total',
                'Total cache hits',
                ['tier', 'namespace'],
                registry=self.registry
            )
            
            self.metrics['cache_misses'] = Counter(
                'cache_misses_total',
                'Total cache misses',
                ['namespace'],
                registry=self.registry
            )
            
            # Cache operation latency
            self.metrics['cache_latency'] = Histogram(
                'cache_operation_duration_seconds',
                'Cache operation latency',
                ['tier', 'operation', 'namespace'],
                buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
                registry=self.registry
            )
            
            # Cache hit rate gauge
            self.metrics['cache_hit_rate'] = Gauge(
                'cache_hit_rate',
                'Cache hit rate by tier',
                ['tier', 'namespace'],
                registry=self.registry
            )
            
            # Cache size gauges
            self.metrics['cache_size'] = Gauge(
                'cache_size_items',
                'Number of items in cache',
                ['tier', 'namespace'],
                registry=self.registry
            )
            
            self.metrics['cache_memory_usage'] = Gauge(
                'cache_memory_usage_bytes',
                'Cache memory usage in bytes',
                ['tier', 'namespace'],
                registry=self.registry
            )
            
            # Cache warming metrics
            self.metrics['cache_warming_duration'] = Histogram(
                'cache_warming_duration_seconds',
                'Cache warming operation duration',
                ['task_name'],
                registry=self.registry
            )
            
            self.metrics['cache_warming_items'] = Counter(
                'cache_warming_items_total',
                'Total items warmed in cache',
                ['task_name', 'cache_type'],
                registry=self.registry
            )
            
            self.logger.info(
                "Prometheus cache metrics initialized",
                metric_count=len(self.metrics)
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to setup Prometheus metrics",
                error=str(e)
            )
            raise
    
    async def export_metrics(self, metrics_data: Dict[str, Any]):
        """
        Export cache metrics to Prometheus format.
        
        @param metrics_data: Cache metrics data from monitoring
        @type metrics_data: Dict[str, Any]
        """
        try:
            for tier, data in metrics_data.items():
                hits = data.get("hits", 0)
                misses = data.get("misses", 0)
                hit_rate = data.get("hit_rate", 0.0)
                avg_latency_ms = data.get("avg_hit_latency_ms", 0.0)
                total_requests = data.get("total_requests", 0)
                
                # Update hit rate gauge
                self.metrics['cache_hit_rate'].labels(
                    tier=tier,
                    namespace="default"
                ).set(hit_rate)
                
                # Note: Counters are typically incremented in real-time
                # Here we're setting them based on aggregated data
                # In production, you'd increment these during actual cache operations
                
                self.logger.debug(
                    "Exported metrics for tier",
                    tier=tier,
                    hits=hits,
                    misses=misses,
                    hit_rate=hit_rate
                )
            
        except Exception as e:
            self.logger.warning(
                "Failed to export metrics to Prometheus",
                error=str(e)
            )
    
    def record_cache_hit(self, 
                        tier: str, 
                        latency_seconds: float,
                        namespace: str = "default"):
        """
        Record a cache hit event.
        
        @param tier: Cache tier (L1, L2, L3)
        @type tier: str
        @param latency_seconds: Operation latency in seconds
        @type latency_seconds: float
        @param namespace: Cache namespace
        @type namespace: str
        """
        try:
            self.metrics['cache_hits'].labels(
                tier=tier,
                namespace=namespace
            ).inc()
            
            self.metrics['cache_latency'].labels(
                tier=tier,
                operation="hit",
                namespace=namespace
            ).observe(latency_seconds)
            
        except Exception as e:
            self.logger.debug(
                "Failed to record cache hit",
                tier=tier,
                namespace=namespace,
                error=str(e)
            )
    
    def record_cache_miss(self, 
                         latency_seconds: float,
                         namespace: str = "default"):
        """
        Record a cache miss event.
        
        @param latency_seconds: Operation latency in seconds
        @type latency_seconds: float
        @param namespace: Cache namespace
        @type namespace: str
        """
        try:
            self.metrics['cache_misses'].labels(
                namespace=namespace
            ).inc()
            
            self.metrics['cache_latency'].labels(
                tier="miss",
                operation="miss",
                namespace=namespace
            ).observe(latency_seconds)
            
        except Exception as e:
            self.logger.debug(
                "Failed to record cache miss",
                namespace=namespace,
                error=str(e)
            )
    
    def record_cache_warming(self,
                           task_name: str,
                           duration_seconds: float,
                           items_warmed: int,
                           cache_type: str):
        """
        Record cache warming metrics.
        
        @param task_name: Name of warming task
        @type task_name: str
        @param duration_seconds: Warming duration in seconds
        @type duration_seconds: float
        @param items_warmed: Number of items warmed
        @type items_warmed: int
        @param cache_type: Type of cache warmed
        @type cache_type: str
        """
        try:
            self.metrics['cache_warming_duration'].labels(
                task_name=task_name
            ).observe(duration_seconds)
            
            self.metrics['cache_warming_items'].labels(
                task_name=task_name,
                cache_type=cache_type
            ).inc(items_warmed)
            
        except Exception as e:
            self.logger.debug(
                "Failed to record cache warming metrics",
                task_name=task_name,
                error=str(e)
            )
    
    def update_cache_size(self,
                         tier: str,
                         size_items: int,
                         memory_bytes: Optional[int] = None,
                         namespace: str = "default"):
        """
        Update cache size metrics.
        
        @param tier: Cache tier
        @type tier: str
        @param size_items: Number of items in cache
        @type size_items: int
        @param memory_bytes: Memory usage in bytes
        @type memory_bytes: Optional[int]
        @param namespace: Cache namespace
        @type namespace: str
        """
        try:
            self.metrics['cache_size'].labels(
                tier=tier,
                namespace=namespace
            ).set(size_items)
            
            if memory_bytes is not None:
                self.metrics['cache_memory_usage'].labels(
                    tier=tier,
                    namespace=namespace
                ).set(memory_bytes)
                
        except Exception as e:
            self.logger.debug(
                "Failed to update cache size metrics",
                tier=tier,
                namespace=namespace,
                error=str(e)
            )
    
    def get_metrics_text(self) -> str:
        """
        Get metrics in Prometheus text format.
        
        @return: Prometheus formatted metrics
        @rtype: str
        """
        try:
            return generate_latest(self.registry).decode('utf-8')
        except Exception as e:
            self.logger.error(
                "Failed to generate Prometheus metrics",
                error=str(e)
            )
            return ""
    
    def get_metrics_info(self) -> Dict[str, Any]:
        """
        Get information about available metrics.
        
        @return: Metrics information
        @rtype: Dict[str, Any]
        """
        return {
            "available": PROMETHEUS_AVAILABLE,
            "metrics_count": len(self.metrics),
            "metric_names": list(self.metrics.keys()),
            "registry_id": id(self.registry)
        }
    
    async def close(self):
        """Close Prometheus exporter (cleanup if needed)."""
        try:
            # Prometheus client doesn't require explicit cleanup
            # but we can clear metrics if needed
            self.logger.info("Prometheus exporter closed")
            
        except Exception as e:
            self.logger.warning(
                "Error closing Prometheus exporter",
                error=str(e)
            )


# Fallback class when Prometheus is not available
class NoOpPrometheusExporter:
    """No-op Prometheus exporter when prometheus_client is not available."""
    
    def __init__(self):
        logger.info("Prometheus client not available - using no-op exporter")
    
    async def export_metrics(self, metrics_data: Dict[str, Any]):
        pass
    
    def record_cache_hit(self, tier: str, latency_seconds: float, namespace: str = "default"):
        pass
    
    def record_cache_miss(self, latency_seconds: float, namespace: str = "default"):
        pass
    
    def record_cache_warming(self, task_name: str, duration_seconds: float, 
                           items_warmed: int, cache_type: str):
        pass
    
    def update_cache_size(self, tier: str, size_items: int, 
                         memory_bytes: Optional[int] = None, namespace: str = "default"):
        pass
    
    def get_metrics_text(self) -> str:
        return "# Prometheus client not available\n"
    
    def get_metrics_info(self) -> Dict[str, Any]:
        return {"available": False, "metrics_count": 0}
    
    async def close(self):
        pass


# Factory function to create appropriate exporter
def create_prometheus_exporter() -> 'PrometheusExporter':
    """
    Create Prometheus exporter, falling back to no-op if not available.
    
    @return: Prometheus exporter instance
    @rtype: PrometheusExporter
    """
    if PROMETHEUS_AVAILABLE:
        return PrometheusExporter()
    else:
        return NoOpPrometheusExporter()
