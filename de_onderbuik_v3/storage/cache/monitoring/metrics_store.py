"""
Redis-based metrics storage for distributed cache monitoring.

This module provides centralized metrics storage using Redis for collecting
and aggregating cache performance metrics across multiple application instances.

Key Features:
- Redis-based centralized storage
- Rolling time windows for metrics
- Atomic counter operations
- Efficient metrics aggregation
- Automatic cleanup of old metrics

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import time
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

import structlog
import redis.asyncio as redis

from de_onderbuik_v3.core.config.settings import get_settings

logger = structlog.get_logger(__name__)


class MetricsStore:
    """
    Redis-based metrics storage for distributed cache monitoring.
    
    This class provides centralized storage and retrieval of cache performance
    metrics using Redis hash structures with rolling time windows.
    """
    
    def __init__(self):
        """Initialize metrics store with Redis connection."""
        settings = get_settings()
        
        # Redis client for metrics storage
        redis_config = settings.get_redis_config()
        if "url" in redis_config:
            self.redis = redis.from_url(redis_config["url"])
        else:
            self.redis = redis.Redis(**redis_config)
        
        self.metrics_prefix = "cache:metrics:"
        self.window_size = 3600  # 1 hour rolling window
        self.retention_windows = 24  # Keep 24 hours of data
        
        self.logger = logger.bind(
            service="metrics_store",
            window_size_minutes=self.window_size // 60,
            retention_hours=self.retention_windows
        )
    
    async def record_hit(self, 
                        cache_tier: str, 
                        latency_ms: float,
                        key_namespace: Optional[str] = None):
        """
        Record cache hit with latency metrics.
        
        @param cache_tier: Cache tier (L1, L2, L3)
        @type cache_tier: str
        @param latency_ms: Operation latency in milliseconds
        @type latency_ms: float
        @param key_namespace: Optional namespace for categorization
        @type key_namespace: Optional[str]
        """
        try:
            current_time = int(time.time())
            window_key = current_time // self.window_size
            
            # Base metrics key
            base_key = f"{self.metrics_prefix}{window_key}:{cache_tier}"
            
            # Namespace-specific key if provided
            namespace_key = None
            if key_namespace:
                namespace_key = f"{self.metrics_prefix}{window_key}:{cache_tier}:{key_namespace}"
            
            # Use pipeline for atomic operations
            pipeline = self.redis.pipeline()
            
            # Record base metrics
            pipeline.hincrby(base_key, "hits", 1)
            pipeline.hincrbyfloat(base_key, "latency_sum", latency_ms)
            pipeline.hincrbyfloat(base_key, "latency_sum_squared", latency_ms * latency_ms)
            pipeline.expire(base_key, self.window_size * self.retention_windows)
            
            # Record namespace metrics if provided
            if namespace_key:
                pipeline.hincrby(namespace_key, "hits", 1)
                pipeline.hincrbyfloat(namespace_key, "latency_sum", latency_ms)
                pipeline.hincrbyfloat(namespace_key, "latency_sum_squared", latency_ms * latency_ms)
                pipeline.expire(namespace_key, self.window_size * self.retention_windows)
            
            await pipeline.execute()
            
            self.logger.debug(
                "Recorded cache hit",
                cache_tier=cache_tier,
                latency_ms=latency_ms,
                namespace=key_namespace
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to record cache hit",
                cache_tier=cache_tier,
                latency_ms=latency_ms,
                namespace=key_namespace,
                error=str(e)
            )
    
    async def record_miss(self, 
                         latency_ms: float,
                         key_namespace: Optional[str] = None):
        """
        Record cache miss with latency metrics.
        
        @param latency_ms: Operation latency in milliseconds
        @type latency_ms: float
        @param key_namespace: Optional namespace for categorization
        @type key_namespace: Optional[str]
        """
        try:
            current_time = int(time.time())
            window_key = current_time // self.window_size
            
            # Base metrics key
            base_key = f"{self.metrics_prefix}{window_key}:overall"
            
            # Namespace-specific key if provided
            namespace_key = None
            if key_namespace:
                namespace_key = f"{self.metrics_prefix}{window_key}:overall:{key_namespace}"
            
            # Use pipeline for atomic operations
            pipeline = self.redis.pipeline()
            
            # Record base metrics
            pipeline.hincrby(base_key, "misses", 1)
            pipeline.hincrbyfloat(base_key, "miss_latency_sum", latency_ms)
            pipeline.hincrbyfloat(base_key, "miss_latency_sum_squared", latency_ms * latency_ms)
            pipeline.expire(base_key, self.window_size * self.retention_windows)
            
            # Record namespace metrics if provided
            if namespace_key:
                pipeline.hincrby(namespace_key, "misses", 1)
                pipeline.hincrbyfloat(namespace_key, "miss_latency_sum", latency_ms)
                pipeline.hincrbyfloat(namespace_key, "miss_latency_sum_squared", latency_ms * latency_ms)
                pipeline.expire(namespace_key, self.window_size * self.retention_windows)
            
            await pipeline.execute()
            
            self.logger.debug(
                "Recorded cache miss",
                latency_ms=latency_ms,
                namespace=key_namespace
            )
            
        except Exception as e:
            self.logger.warning(
                "Failed to record cache miss",
                latency_ms=latency_ms,
                namespace=key_namespace,
                error=str(e)
            )
    
    async def get_metrics(self, 
                         window_count: int = 1,
                         include_namespaces: bool = False) -> Dict[str, Any]:
        """
        Get aggregated cache metrics from recent windows.
        
        @param window_count: Number of recent windows to aggregate
        @type window_count: int
        @param include_namespaces: Whether to include namespace breakdown
        @type include_namespaces: bool
        @return: Aggregated metrics
        @rtype: Dict[str, Any]
        """
        try:
            current_time = int(time.time())
            current_window = current_time // self.window_size
            
            metrics = {}
            namespace_metrics = {}
            
            # Aggregate metrics from recent windows
            for i in range(window_count):
                window_key = current_window - i
                
                # Use SCAN to find all metrics keys in this window
                cursor = 0
                pattern = f"{self.metrics_prefix}{window_key}:*"
                
                while True:
                    cursor, keys = await self.redis.scan(
                        cursor,
                        match=pattern,
                        count=100
                    )
                    
                    for key in keys:
                        # Parse key to extract tier and namespace
                        key_parts = key.split(":")
                        if len(key_parts) >= 4:
                            tier = key_parts[3]
                            namespace = key_parts[4] if len(key_parts) > 4 else None
                            
                            # Get metrics for this key
                            stats = await self.redis.hgetall(key)
                            
                            if stats:
                                # Convert to proper types
                                processed_stats = self._process_raw_stats(stats)
                                
                                if namespace and include_namespaces:
                                    # Store namespace-specific metrics
                                    if namespace not in namespace_metrics:
                                        namespace_metrics[namespace] = {}
                                    if tier not in namespace_metrics[namespace]:
                                        namespace_metrics[namespace][tier] = {
                                            "hits": 0, "misses": 0, "latency_sum": 0.0,
                                            "latency_sum_squared": 0.0, "miss_latency_sum": 0.0,
                                            "miss_latency_sum_squared": 0.0
                                        }
                                    
                                    # Aggregate namespace metrics
                                    for metric_name, value in processed_stats.items():
                                        namespace_metrics[namespace][tier][metric_name] += value
                                else:
                                    # Store tier-level metrics
                                    if tier not in metrics:
                                        metrics[tier] = {
                                            "hits": 0, "misses": 0, "latency_sum": 0.0,
                                            "latency_sum_squared": 0.0, "miss_latency_sum": 0.0,
                                            "miss_latency_sum_squared": 0.0
                                        }
                                    
                                    # Aggregate tier metrics
                                    for metric_name, value in processed_stats.items():
                                        metrics[tier][metric_name] += value
                    
                    if cursor == 0:
                        break
            
            # Calculate derived metrics
            calculated_metrics = self._calculate_derived_metrics(metrics)
            
            result = {
                "window_count": window_count,
                "window_size_seconds": self.window_size,
                "metrics": calculated_metrics,
                "timestamp": datetime.now().isoformat()
            }
            
            if include_namespaces and namespace_metrics:
                result["namespace_metrics"] = self._calculate_namespace_derived_metrics(namespace_metrics)
            
            return result
            
        except Exception as e:
            self.logger.error(
                "Failed to get cache metrics",
                window_count=window_count,
                error=str(e)
            )
            return {"error": str(e)}
    
    def _process_raw_stats(self, raw_stats: Dict) -> Dict[str, float]:
        """Process raw Redis stats to proper types."""
        processed = {}
        
        for key, value in raw_stats.items():
            key_str = key.decode() if isinstance(key, bytes) else key
            
            if key_str in ["hits", "misses"]:
                processed[key_str] = int(value)
            else:
                processed[key_str] = float(value)
        
        return processed
    
    def _calculate_derived_metrics(self, raw_metrics: Dict) -> Dict[str, Any]:
        """Calculate derived metrics like hit rates and average latencies."""
        calculated = {}
        
        for tier, stats in raw_metrics.items():
            hits = stats.get("hits", 0)
            misses = stats.get("misses", 0)
            latency_sum = stats.get("latency_sum", 0.0)
            latency_sum_squared = stats.get("latency_sum_squared", 0.0)
            miss_latency_sum = stats.get("miss_latency_sum", 0.0)
            miss_latency_sum_squared = stats.get("miss_latency_sum_squared", 0.0)
            
            total_requests = hits + misses
            
            calculated[tier] = {
                "hits": hits,
                "misses": misses,
                "total_requests": total_requests,
                "hit_rate": hits / total_requests if total_requests > 0 else 0.0,
                "miss_rate": misses / total_requests if total_requests > 0 else 0.0,
                "avg_hit_latency_ms": latency_sum / hits if hits > 0 else 0.0,
                "avg_miss_latency_ms": miss_latency_sum / misses if misses > 0 else 0.0,
                "hit_latency_stddev": self._calculate_stddev(latency_sum, latency_sum_squared, hits),
                "miss_latency_stddev": self._calculate_stddev(miss_latency_sum, miss_latency_sum_squared, misses)
            }
        
        return calculated
    
    def _calculate_namespace_derived_metrics(self, namespace_metrics: Dict) -> Dict[str, Any]:
        """Calculate derived metrics for namespace breakdown."""
        calculated = {}
        
        for namespace, tiers in namespace_metrics.items():
            calculated[namespace] = self._calculate_derived_metrics(tiers)
        
        return calculated
    
    def _calculate_stddev(self, sum_val: float, sum_squared: float, count: int) -> float:
        """Calculate standard deviation from sum and sum of squares."""
        if count <= 1:
            return 0.0
        
        mean = sum_val / count
        variance = (sum_squared / count) - (mean * mean)
        
        return variance ** 0.5 if variance > 0 else 0.0
    
    async def get_historical_metrics(self, 
                                   hours: int = 24) -> List[Dict[str, Any]]:
        """
        Get historical metrics for the specified number of hours.
        
        @param hours: Number of hours of history to retrieve
        @type hours: int
        @return: List of metrics by time window
        @rtype: List[Dict[str, Any]]
        """
        try:
            current_time = int(time.time())
            current_window = current_time // self.window_size
            windows_to_fetch = min(hours, self.retention_windows)
            
            historical_data = []
            
            for i in range(windows_to_fetch):
                window_key = current_window - i
                window_start = window_key * self.window_size
                
                # Get metrics for this window
                window_metrics = await self.get_metrics(window_count=1)
                
                if window_metrics.get("metrics"):
                    historical_data.append({
                        "window_start": datetime.fromtimestamp(window_start).isoformat(),
                        "window_end": datetime.fromtimestamp(window_start + self.window_size).isoformat(),
                        "metrics": window_metrics["metrics"]
                    })
            
            return historical_data
            
        except Exception as e:
            self.logger.error(
                "Failed to get historical metrics",
                hours=hours,
                error=str(e)
            )
            return []
    
    async def cleanup_old_metrics(self):
        """Clean up metrics older than retention period."""
        try:
            current_time = int(time.time())
            current_window = current_time // self.window_size
            cutoff_window = current_window - self.retention_windows
            
            cleaned_count = 0
            
            # Use SCAN to find old metrics keys
            cursor = 0
            
            while True:
                cursor, keys = await self.redis.scan(
                    cursor,
                    match=f"{self.metrics_prefix}*",
                    count=100
                )
                
                for key in keys:
                    # Extract window number from key
                    key_parts = key.split(":")
                    if len(key_parts) >= 3:
                        try:
                            window_num = int(key_parts[2])
                            if window_num < cutoff_window:
                                await self.redis.delete(key)
                                cleaned_count += 1
                        except (ValueError, IndexError):
                            continue
                
                if cursor == 0:
                    break
            
            if cleaned_count > 0:
                self.logger.info(
                    "Cleaned old metrics",
                    count=cleaned_count,
                    cutoff_window=cutoff_window
                )
            
        except Exception as e:
            self.logger.warning(
                "Failed to cleanup old metrics",
                error=str(e)
            )
    
    async def close(self):
        """Close Redis connections gracefully."""
        try:
            await self.redis.close()
            self.logger.info("Metrics store connections closed")
        except Exception as e:
            self.logger.warning(
                "Error closing metrics store connections",
                error=str(e)
            )
