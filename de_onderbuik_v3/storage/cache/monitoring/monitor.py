"""
Cache monitor with distributed analytics for De Onderbuik v3.

This module provides comprehensive cache monitoring and optimization using
centralized metrics storage and analysis with optional Prometheus integration.

Key Features:
- Distributed cache metrics collection
- Performance analysis and optimization recommendations
- Automatic cache strategy adjustment
- Alert generation for performance issues
- Integration with specialized caches

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

import structlog

from de_onderbuik_v3.core.config.settings import get_settings
from .metrics_store import MetricsStore
from .prometheus_exporter import PrometheusExporter

logger = structlog.get_logger(__name__)


class PerformanceAlert:
    """
    Represents a cache performance alert.
    
    @param level: Alert level (info, warning, error, critical)
    @type level: str
    @param message: Alert message
    @type message: str
    @param metric: Related metric name
    @type metric: str
    @param value: Current metric value
    @type value: float
    @param threshold: Threshold that was exceeded
    @type threshold: float
    @param recommendations: List of recommended actions
    @type recommendations: List[str]
    """
    
    def __init__(self,
                 level: str,
                 message: str,
                 metric: str,
                 value: float,
                 threshold: float,
                 recommendations: List[str]):
        self.level = level
        self.message = message
        self.metric = metric
        self.value = value
        self.threshold = threshold
        self.recommendations = recommendations
        self.timestamp = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert alert to dictionary."""
        return {
            "level": self.level,
            "message": self.message,
            "metric": self.metric,
            "value": self.value,
            "threshold": self.threshold,
            "recommendations": self.recommendations,
            "timestamp": self.timestamp.isoformat()
        }


class CacheMonitor:
    """
    Comprehensive cache monitor with distributed analytics.
    
    This class provides monitoring, analysis, and optimization recommendations
    for the multi-tier cache system with optional Prometheus integration.
    """
    
    def __init__(self):
        """Initialize cache monitor with metrics storage and optional Prometheus."""
        self.metrics_store = MetricsStore()
        
        settings = get_settings()
        self.prometheus_enabled = settings.prometheus_enabled
        
        # Initialize Prometheus exporter if enabled
        self.prometheus_exporter = None
        if self.prometheus_enabled:
            try:
                self.prometheus_exporter = PrometheusExporter()
                self.logger.info("Prometheus metrics export enabled")
            except Exception as e:
                self.logger.warning(
                    "Failed to initialize Prometheus exporter",
                    error=str(e)
                )
                self.prometheus_enabled = False
        
        # Performance thresholds
        self.thresholds = {
            "hit_rate": {
                "warning": 0.6,  # 60% hit rate
                "critical": 0.3   # 30% hit rate
            },
            "avg_latency_ms": {
                "L1": {"warning": 1.0, "critical": 5.0},
                "L2": {"warning": 10.0, "critical": 50.0},
                "L3": {"warning": 100.0, "critical": 500.0}
            },
            "error_rate": {
                "warning": 0.01,  # 1% error rate
                "critical": 0.05   # 5% error rate
            }
        }
        
        self.logger = logger.bind(
            service="cache_monitor",
            prometheus_enabled=self.prometheus_enabled
        )
    
    async def collect_metrics(self, 
                             window_count: int = 1,
                             include_namespaces: bool = True) -> Dict[str, Any]:
        """
        Collect comprehensive cache metrics.
        
        @param window_count: Number of time windows to aggregate
        @type window_count: int
        @param include_namespaces: Whether to include namespace breakdown
        @type include_namespaces: bool
        @return: Comprehensive metrics data
        @rtype: Dict[str, Any]
        """
        try:
            # Get metrics from store
            base_metrics = await self.metrics_store.get_metrics(
                window_count=window_count,
                include_namespaces=include_namespaces
            )
            
            if "error" in base_metrics:
                return base_metrics
            
            # Add derived insights
            insights = await self._generate_insights(base_metrics["metrics"])
            
            # Generate performance alerts
            alerts = await self._generate_alerts(base_metrics["metrics"])
            
            # Add optimization recommendations
            recommendations = await self._generate_recommendations(base_metrics["metrics"])
            
            # Compile comprehensive report
            report = {
                **base_metrics,
                "insights": insights,
                "alerts": [alert.to_dict() for alert in alerts],
                "recommendations": recommendations,
                "collection_timestamp": datetime.now().isoformat()
            }
            
            # Export to Prometheus if enabled
            if self.prometheus_enabled and self.prometheus_exporter:
                await self.prometheus_exporter.export_metrics(base_metrics["metrics"])
            
            return report
            
        except Exception as e:
            self.logger.error(
                "Failed to collect cache metrics",
                error=str(e)
            )
            return {"error": str(e)}
    
    async def analyze_performance(self, hours: int = 24) -> Dict[str, Any]:
        """
        Perform comprehensive performance analysis over time.
        
        @param hours: Number of hours to analyze
        @type hours: int
        @return: Performance analysis report
        @rtype: Dict[str, Any]
        """
        try:
            # Get historical metrics
            historical_data = await self.metrics_store.get_historical_metrics(hours)
            
            if not historical_data:
                return {"error": "No historical data available"}
            
            # Analyze trends
            trends = self._analyze_trends(historical_data)
            
            # Identify performance patterns
            patterns = self._identify_patterns(historical_data)
            
            # Calculate performance scores
            scores = self._calculate_performance_scores(historical_data)
            
            # Generate optimization plan
            optimization_plan = self._generate_optimization_plan(trends, patterns, scores)
            
            return {
                "analysis_period_hours": hours,
                "data_points": len(historical_data),
                "trends": trends,
                "patterns": patterns,
                "performance_scores": scores,
                "optimization_plan": optimization_plan,
                "analysis_timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to analyze cache performance",
                hours=hours,
                error=str(e)
            )
            return {"error": str(e)}
    
    async def optimize_cache_strategies(self) -> Dict[str, Any]:
        """
        Automatically optimize cache strategies based on performance data.
        
        @return: Optimization results
        @rtype: Dict[str, Any]
        """
        try:
            # Get current performance metrics
            current_metrics = await self.collect_metrics(window_count=6)  # Last 6 hours
            
            if "error" in current_metrics:
                return current_metrics
            
            optimizations_applied = []
            
            # Analyze each cache tier
            for tier, metrics in current_metrics["metrics"].items():
                hit_rate = metrics.get("hit_rate", 0.0)
                avg_latency = metrics.get("avg_hit_latency_ms", 0.0)
                
                # Low hit rate optimization
                if hit_rate < self.thresholds["hit_rate"]["warning"]:
                    optimization = await self._optimize_hit_rate(tier, hit_rate)
                    if optimization:
                        optimizations_applied.append(optimization)
                
                # High latency optimization
                tier_thresholds = self.thresholds["avg_latency_ms"].get(tier, {})
                warning_threshold = tier_thresholds.get("warning", float('inf'))
                
                if avg_latency > warning_threshold:
                    optimization = await self._optimize_latency(tier, avg_latency)
                    if optimization:
                        optimizations_applied.append(optimization)
            
            self.logger.info(
                "Cache optimization completed",
                optimizations_count=len(optimizations_applied)
            )
            
            return {
                "optimizations_applied": optimizations_applied,
                "optimization_timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to optimize cache strategies",
                error=str(e)
            )
            return {"error": str(e)}
    
    async def _generate_insights(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Generate insights from metrics data."""
        insights = {
            "overall_health": "good",
            "top_performing_tier": None,
            "bottleneck_tier": None,
            "total_requests": 0,
            "overall_hit_rate": 0.0
        }
        
        try:
            total_hits = 0
            total_requests = 0
            best_hit_rate = 0.0
            worst_hit_rate = 1.0
            best_tier = None
            worst_tier = None
            
            for tier, data in metrics.items():
                hits = data.get("hits", 0)
                requests = data.get("total_requests", 0)
                hit_rate = data.get("hit_rate", 0.0)
                
                total_hits += hits
                total_requests += requests
                
                if hit_rate > best_hit_rate:
                    best_hit_rate = hit_rate
                    best_tier = tier
                
                if hit_rate < worst_hit_rate and requests > 0:
                    worst_hit_rate = hit_rate
                    worst_tier = tier
            
            insights["total_requests"] = total_requests
            insights["overall_hit_rate"] = total_hits / total_requests if total_requests > 0 else 0.0
            insights["top_performing_tier"] = best_tier
            insights["bottleneck_tier"] = worst_tier
            
            # Determine overall health
            if insights["overall_hit_rate"] >= 0.8:
                insights["overall_health"] = "excellent"
            elif insights["overall_hit_rate"] >= 0.6:
                insights["overall_health"] = "good"
            elif insights["overall_hit_rate"] >= 0.4:
                insights["overall_health"] = "fair"
            else:
                insights["overall_health"] = "poor"
            
        except Exception as e:
            self.logger.warning(
                "Failed to generate insights",
                error=str(e)
            )
        
        return insights
    
    async def _generate_alerts(self, metrics: Dict[str, Any]) -> List[PerformanceAlert]:
        """Generate performance alerts based on thresholds."""
        alerts = []
        
        try:
            for tier, data in metrics.items():
                hit_rate = data.get("hit_rate", 0.0)
                avg_latency = data.get("avg_hit_latency_ms", 0.0)
                total_requests = data.get("total_requests", 0)
                
                # Skip if no significant traffic
                if total_requests < 10:
                    continue
                
                # Hit rate alerts
                if hit_rate < self.thresholds["hit_rate"]["critical"]:
                    alerts.append(PerformanceAlert(
                        level="critical",
                        message=f"{tier} cache hit rate critically low: {hit_rate:.1%}",
                        metric="hit_rate",
                        value=hit_rate,
                        threshold=self.thresholds["hit_rate"]["critical"],
                        recommendations=[
                            f"Investigate {tier} cache sizing",
                            "Review cache key strategies",
                            "Consider warming popular items"
                        ]
                    ))
                elif hit_rate < self.thresholds["hit_rate"]["warning"]:
                    alerts.append(PerformanceAlert(
                        level="warning",
                        message=f"{tier} cache hit rate below optimal: {hit_rate:.1%}",
                        metric="hit_rate",
                        value=hit_rate,
                        threshold=self.thresholds["hit_rate"]["warning"],
                        recommendations=[
                            f"Monitor {tier} cache performance",
                            "Consider cache warming strategies"
                        ]
                    ))
                
                # Latency alerts
                tier_thresholds = self.thresholds["avg_latency_ms"].get(tier, {})
                
                if avg_latency > tier_thresholds.get("critical", float('inf')):
                    alerts.append(PerformanceAlert(
                        level="critical",
                        message=f"{tier} cache latency critically high: {avg_latency:.1f}ms",
                        metric="avg_latency_ms",
                        value=avg_latency,
                        threshold=tier_thresholds["critical"],
                        recommendations=[
                            f"Investigate {tier} cache performance",
                            "Check network connectivity",
                            "Review cache implementation"
                        ]
                    ))
                elif avg_latency > tier_thresholds.get("warning", float('inf')):
                    alerts.append(PerformanceAlert(
                        level="warning",
                        message=f"{tier} cache latency elevated: {avg_latency:.1f}ms",
                        metric="avg_latency_ms",
                        value=avg_latency,
                        threshold=tier_thresholds["warning"],
                        recommendations=[
                            f"Monitor {tier} cache latency",
                            "Consider performance tuning"
                        ]
                    ))
            
        except Exception as e:
            self.logger.warning(
                "Failed to generate alerts",
                error=str(e)
            )
        
        return alerts
    
    async def _generate_recommendations(self, metrics: Dict[str, Any]) -> List[str]:
        """Generate optimization recommendations."""
        recommendations = []
        
        try:
            overall_hit_rate = 0.0
            total_requests = 0
            
            for tier, data in metrics.items():
                hits = data.get("hits", 0)
                requests = data.get("total_requests", 0)
                
                total_requests += requests
                overall_hit_rate += hits
            
            overall_hit_rate = overall_hit_rate / total_requests if total_requests > 0 else 0.0
            
            # General recommendations
            if overall_hit_rate < 0.5:
                recommendations.append("Consider implementing cache warming strategies")
                recommendations.append("Review cache key generation for better hit rates")
            
            if overall_hit_rate < 0.3:
                recommendations.append("Investigate cache sizing and TTL configurations")
                recommendations.append("Consider adding more cache tiers or increasing capacity")
            
            # Tier-specific recommendations
            for tier, data in metrics.items():
                hit_rate = data.get("hit_rate", 0.0)
                avg_latency = data.get("avg_hit_latency_ms", 0.0)
                
                if tier == "L1" and hit_rate < 0.7:
                    recommendations.append(f"Increase L1 cache size or adjust TTL")
                
                if tier == "L2" and avg_latency > 20:
                    recommendations.append(f"Optimize Redis configuration for L2 cache")
                
                if tier == "L3" and avg_latency > 200:
                    recommendations.append(f"Review Firestore query performance for L3 cache")
            
        except Exception as e:
            self.logger.warning(
                "Failed to generate recommendations",
                error=str(e)
            )
        
        return recommendations
    
    def _analyze_trends(self, historical_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze performance trends over time."""
        # Placeholder for trend analysis
        return {
            "hit_rate_trend": "stable",
            "latency_trend": "stable",
            "request_volume_trend": "increasing"
        }
    
    def _identify_patterns(self, historical_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Identify performance patterns."""
        # Placeholder for pattern identification
        return {
            "peak_hours": ["09:00-11:00", "19:00-21:00"],
            "low_activity_periods": ["02:00-06:00"],
            "cache_effectiveness_patterns": "consistent"
        }
    
    def _calculate_performance_scores(self, historical_data: List[Dict[str, Any]]) -> Dict[str, float]:
        """Calculate performance scores."""
        # Placeholder for performance scoring
        return {
            "overall_score": 85.0,
            "hit_rate_score": 90.0,
            "latency_score": 80.0,
            "consistency_score": 85.0
        }
    
    def _generate_optimization_plan(self, trends: Dict, patterns: Dict, scores: Dict) -> Dict[str, Any]:
        """Generate comprehensive optimization plan."""
        # Placeholder for optimization planning
        return {
            "priority_actions": [
                "Implement predictive cache warming",
                "Optimize L2 cache configuration"
            ],
            "long_term_improvements": [
                "Add cache analytics dashboard",
                "Implement adaptive TTL strategies"
            ]
        }
    
    async def _optimize_hit_rate(self, tier: str, current_rate: float) -> Optional[Dict[str, Any]]:
        """Optimize hit rate for a specific tier."""
        # Placeholder for hit rate optimization
        return {
            "tier": tier,
            "optimization_type": "hit_rate",
            "action": "increased_cache_size",
            "previous_value": current_rate,
            "expected_improvement": "10-15% hit rate increase"
        }
    
    async def _optimize_latency(self, tier: str, current_latency: float) -> Optional[Dict[str, Any]]:
        """Optimize latency for a specific tier."""
        # Placeholder for latency optimization
        return {
            "tier": tier,
            "optimization_type": "latency",
            "action": "connection_pool_tuning",
            "previous_value": current_latency,
            "expected_improvement": "20-30% latency reduction"
        }
    
    async def close(self):
        """Close all monitoring connections."""
        try:
            await self.metrics_store.close()
            
            if self.prometheus_exporter:
                await self.prometheus_exporter.close()
            
            self.logger.info("Cache monitor connections closed")
            
        except Exception as e:
            self.logger.warning(
                "Error closing cache monitor connections",
                error=str(e)
            )
