"""
Real-time cost monitoring with threshold alerts and analytics.
"""

import json
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from collections import defaultdict

from utils.cost_tracker import CostTracker, APICost
from utils.logging_config import StructuredLogger


@dataclass
class CostThreshold:
    """Cost threshold configuration."""
    name: str
    threshold_usd: float
    time_window_minutes: int
    service: Optional[str] = None
    enabled: bool = True


@dataclass
class CostAlert:
    """Cost threshold alert."""
    threshold_name: str
    actual_cost: float
    threshold_cost: float
    time_window: str
    service: Optional[str] = None
    request_ids: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.utcnow)


class RealTimeCostMonitor:
    """Monitor costs in real-time and alert on thresholds."""

    def __init__(self, cost_tracker: CostTracker, logger: StructuredLogger):
        self.cost_tracker = cost_tracker
        self.logger = logger
        
        # Default thresholds - can be configured
        self.thresholds = [
            CostThreshold("per_request_high", 0.50, 0),  # Single request
            CostThreshold("per_hour_moderate", 5.00, 60),  # Hourly
            CostThreshold("per_day_high", 50.00, 1440),  # Daily
            CostThreshold("openrouter_hourly", 3.00, 60, "openrouter"),
            CostThreshold("tavily_hourly", 1.00, 60, "tavily"),
            CostThreshold("firestore_hourly", 0.50, 60, "firestore"),
            CostThreshold("replicate_hourly", 2.00, 60, "replicate")
        ]
        
        self.alerts_history: List[CostAlert] = []
        self.alert_cooldown: Dict[str, datetime] = {}  # Prevent spam
        self.cooldown_minutes = 15

    async def check_request_cost(self, request_id: str) -> List[CostAlert]:
        """Check if request cost exceeds thresholds."""
        alerts = []
        cost_data = self.cost_tracker.get_request_cost(request_id)
        total_cost = cost_data['total_cost_usd']

        # Check per-request thresholds
        for threshold in self.thresholds:
            if not threshold.enabled or threshold.time_window_minutes > 0:
                continue
                
            if threshold.service:
                # Service-specific check
                service_cost = cost_data.get('service_summary', {}).get(threshold.service, 0.0)
                if service_cost > threshold.threshold_usd:
                    alert = self._create_alert(
                        threshold, service_cost, [request_id], threshold.service
                    )
                    alerts.append(alert)
            else:
                # Total request cost check
                if total_cost > threshold.threshold_usd:
                    alert = self._create_alert(
                        threshold, total_cost, [request_id]
                    )
                    alerts.append(alert)

        # Log alerts
        for alert in alerts:
            await self._log_alert(alert)
            
        return alerts

    async def check_time_window_costs(self) -> List[CostAlert]:
        """Check costs over time windows (hourly, daily)."""
        alerts = []
        now = datetime.utcnow()

        for threshold in self.thresholds:
            if not threshold.enabled or threshold.time_window_minutes == 0:
                continue
                
            # Skip if in cooldown
            if self._is_in_cooldown(threshold.name):
                continue

            window_start = now - timedelta(minutes=threshold.time_window_minutes)
            cost_data = self._calculate_window_cost(window_start, now, threshold.service)
            
            if cost_data['total_cost'] > threshold.threshold_usd:
                alert = self._create_alert(
                    threshold, 
                    cost_data['total_cost'], 
                    cost_data['request_ids'],
                    threshold.service
                )
                alerts.append(alert)
                self.alert_cooldown[threshold.name] = now

        # Log alerts
        for alert in alerts:
            await self._log_alert(alert)
            
        return alerts

    def _calculate_window_cost(
        self, 
        start_time: datetime, 
        end_time: datetime, 
        service: Optional[str] = None
    ) -> Dict[str, Any]:
        """Calculate cost within time window."""
        total_cost = 0.0
        request_ids = set()
        
        for cost in self.cost_tracker.costs:
            if start_time <= cost.timestamp <= end_time:
                if service is None or cost.service == service:
                    total_cost += cost.cost_usd
                    request_ids.add(cost.request_id)
        
        return {
            'total_cost': total_cost,
            'request_ids': list(request_ids),
            'window_start': start_time.isoformat(),
            'window_end': end_time.isoformat()
        }

    def _create_alert(
        self, 
        threshold: CostThreshold, 
        actual_cost: float, 
        request_ids: List[str],
        service: Optional[str] = None
    ) -> CostAlert:
        """Create cost alert."""
        time_window = f"{threshold.time_window_minutes}min" if threshold.time_window_minutes > 0 else "single_request"
        
        alert = CostAlert(
            threshold_name=threshold.name,
            actual_cost=actual_cost,
            threshold_cost=threshold.threshold_usd,
            time_window=time_window,
            service=service,
            request_ids=request_ids
        )
        
        self.alerts_history.append(alert)
        return alert

    async def _log_alert(self, alert: CostAlert):
        """Log cost alert."""
        self.logger.log_error(
            error_type="cost_threshold_exceeded",
            error_message=f"Cost threshold '{alert.threshold_name}' exceeded: ${alert.actual_cost:.4f} > ${alert.threshold_cost:.4f}",
            context={
                "alert": {
                    "threshold_name": alert.threshold_name,
                    "actual_cost_usd": alert.actual_cost,
                    "threshold_cost_usd": alert.threshold_cost,
                    "time_window": alert.time_window,
                    "service": alert.service,
                    "request_count": len(alert.request_ids),
                    "request_ids": alert.request_ids[:5]  # Limit for log size
                }
            }
        )

    def _is_in_cooldown(self, threshold_name: str) -> bool:
        """Check if threshold is in cooldown period."""
        if threshold_name not in self.alert_cooldown:
            return False
            
        cooldown_end = self.alert_cooldown[threshold_name] + timedelta(minutes=self.cooldown_minutes)
        return datetime.utcnow() < cooldown_end

    def get_cost_analytics(self, hours: int = 24) -> Dict[str, Any]:
        """Get cost analytics for the past N hours."""
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)
        
        # Filter costs within time window
        relevant_costs = [
            cost for cost in self.cost_tracker.costs
            if start_time <= cost.timestamp <= end_time
        ]
        
        if not relevant_costs:
            return {
                "time_window_hours": hours,
                "total_cost_usd": 0.0,
                "request_count": 0,
                "service_breakdown": {},
                "operation_breakdown": {},
                "hourly_breakdown": []
            }
        
        # Calculate analytics
        total_cost = sum(cost.cost_usd for cost in relevant_costs)
        request_ids = set(cost.request_id for cost in relevant_costs)
        
        # Service breakdown
        service_breakdown = defaultdict(float)
        operation_breakdown = defaultdict(float)
        
        for cost in relevant_costs:
            service_breakdown[cost.service] += cost.cost_usd
            operation_key = f"{cost.service}.{cost.operation}"
            operation_breakdown[operation_key] += cost.cost_usd
        
        # Hourly breakdown
        hourly_breakdown = self._calculate_hourly_breakdown(relevant_costs, hours)
        
        return {
            "time_window_hours": hours,
            "total_cost_usd": total_cost,
            "request_count": len(request_ids),
            "average_cost_per_request": total_cost / len(request_ids) if request_ids else 0,
            "service_breakdown": dict(service_breakdown),
            "operation_breakdown": dict(operation_breakdown),
            "hourly_breakdown": hourly_breakdown,
            "alerts_count": len([a for a in self.alerts_history if start_time <= a.timestamp <= end_time])
        }

    def _calculate_hourly_breakdown(self, costs: List[APICost], hours: int) -> List[Dict[str, Any]]:
        """Calculate cost breakdown by hour."""
        hourly_costs = defaultdict(float)
        
        for cost in costs:
            # Round to hour
            hour_key = cost.timestamp.replace(minute=0, second=0, microsecond=0)
            hourly_costs[hour_key] += cost.cost_usd
        
        # Create ordered list
        end_time = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
        breakdown = []
        
        for i in range(hours):
            hour = end_time - timedelta(hours=i)
            breakdown.append({
                "hour": hour.isoformat(),
                "cost_usd": hourly_costs.get(hour, 0.0)
            })
        
        return list(reversed(breakdown))

    def configure_threshold(
        self, 
        name: str, 
        threshold_usd: float, 
        time_window_minutes: int = 0,
        service: Optional[str] = None,
        enabled: bool = True
    ):
        """Configure or update cost threshold."""
        # Remove existing threshold with same name
        self.thresholds = [t for t in self.thresholds if t.name != name]
        
        # Add new threshold
        self.thresholds.append(CostThreshold(
            name=name,
            threshold_usd=threshold_usd,
            time_window_minutes=time_window_minutes,
            service=service,
            enabled=enabled
        ))

    async def start_monitoring(self, check_interval_seconds: int = 300):
        """Start continuous cost monitoring."""
        self.logger.logger.info(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "cost_monitoring_started",
            "check_interval_seconds": check_interval_seconds,
            "thresholds_count": len([t for t in self.thresholds if t.enabled])
        }))
        
        while True:
            try:
                await self.check_time_window_costs()
                await asyncio.sleep(check_interval_seconds)
            except Exception as e:
                self.logger.log_error(
                    "cost_monitoring_error",
                    str(e),
                    {"check_interval_seconds": check_interval_seconds}
                )
                await asyncio.sleep(60)  # Wait before retrying

    def export_analytics_json(self, hours: int = 24) -> str:
        """Export cost analytics as JSON."""
        analytics = self.get_cost_analytics(hours)
        return json.dumps(analytics, indent=2)


class CostOptimizationAnalyzer:
    """Analyze cost patterns and suggest optimizations."""
    
    def __init__(self, cost_tracker: CostTracker, logger: StructuredLogger):
        self.cost_tracker = cost_tracker
        self.logger = logger

    def analyze_cost_patterns(self, hours: int = 24) -> Dict[str, Any]:
        """Analyze cost patterns and identify optimization opportunities."""
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)
        
        relevant_costs = [
            cost for cost in self.cost_tracker.costs
            if start_time <= cost.timestamp <= end_time
        ]
        
        if not relevant_costs:
            return {"recommendations": [], "analysis": {}}
        
        analysis = {
            "total_cost": sum(c.cost_usd for c in relevant_costs),
            "request_count": len(set(c.request_id for c in relevant_costs)),
            "service_analysis": self._analyze_by_service(relevant_costs),
            "expensive_requests": self._find_expensive_requests(relevant_costs),
            "duplicate_detection_savings": self._calculate_duplicate_savings()
        }
        
        recommendations = self._generate_recommendations(analysis)
        
        return {
            "analysis": analysis,
            "recommendations": recommendations,
            "analysis_period_hours": hours
        }

    def _analyze_by_service(self, costs: List[APICost]) -> Dict[str, Any]:
        """Analyze costs by service."""
        service_stats = defaultdict(lambda: {
            'total_cost': 0.0,
            'request_count': 0,
            'avg_cost_per_request': 0.0,
            'operations': defaultdict(float)
        })
        
        request_costs = defaultdict(float)
        
        for cost in costs:
            service_stats[cost.service]['total_cost'] += cost.cost_usd
            service_stats[cost.service]['operations'][cost.operation] += cost.cost_usd
            request_costs[cost.request_id] += cost.cost_usd
        
        # Calculate averages
        for service, stats in service_stats.items():
            service_requests = len(set(
                c.request_id for c in costs if c.service == service
            ))
            stats['request_count'] = service_requests
            stats['avg_cost_per_request'] = stats['total_cost'] / service_requests if service_requests > 0 else 0
            stats['operations'] = dict(stats['operations'])
        
        return dict(service_stats)

    def _find_expensive_requests(self, costs: List[APICost], top_n: int = 10) -> List[Dict[str, Any]]:
        """Find most expensive requests."""
        request_costs = defaultdict(float)
        request_services = defaultdict(set)
        
        for cost in costs:
            request_costs[cost.request_id] += cost.cost_usd
            request_services[cost.request_id].add(cost.service)
        
        # Sort by cost
        expensive_requests = sorted(
            request_costs.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:top_n]
        
        return [
            {
                "request_id": req_id,
                "total_cost_usd": cost,
                "services_used": list(request_services[req_id])
            }
            for req_id, cost in expensive_requests
        ]

    def _calculate_duplicate_savings(self) -> Dict[str, Any]:
        """Calculate savings from duplicate detection."""
        # This would analyze how much we saved by detecting duplicates
        # For now, return placeholder data
        return {
            "estimated_savings_usd": 0.0,
            "duplicate_requests_avoided": 0,
            "cache_hit_rate": 0.0
        }

    def _generate_recommendations(self, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate cost optimization recommendations."""
        recommendations = []
        
        # High-cost service recommendations
        service_analysis = analysis['service_analysis']
        total_cost = analysis['total_cost']
        
        for service, stats in service_analysis.items():
            service_percentage = (stats['total_cost'] / total_cost) * 100
            
            if service_percentage > 50:
                recommendations.append({
                    "type": "high_cost_service",
                    "priority": "high",
                    "service": service,
                    "message": f"{service} accounts for {service_percentage:.1f}% of costs",
                    "suggestion": f"Consider optimizing {service} usage or exploring alternatives"
                })
            
            if stats['avg_cost_per_request'] > 0.10:
                recommendations.append({
                    "type": "expensive_requests",
                    "priority": "medium", 
                    "service": service,
                    "message": f"Average {service} cost per request: ${stats['avg_cost_per_request']:.4f}",
                    "suggestion": "Review request patterns and consider caching or batching"
                })
        
        # Expensive individual requests
        expensive_requests = analysis['expensive_requests']
        if expensive_requests and expensive_requests[0]['total_cost_usd'] > 0.25:
            recommendations.append({
                "type": "expensive_individual_requests",
                "priority": "medium",
                "message": f"Found requests costing over $0.25 (max: ${expensive_requests[0]['total_cost_usd']:.4f})",
                "suggestion": "Investigate high-cost requests for optimization opportunities"
            })
        
        return recommendations


def create_cost_monitor(cost_tracker: CostTracker, logger: StructuredLogger) -> RealTimeCostMonitor:
    """Factory function to create cost monitor."""
    return RealTimeCostMonitor(cost_tracker, logger)


def create_optimization_analyzer(cost_tracker: CostTracker, logger: StructuredLogger) -> CostOptimizationAnalyzer:
    """Factory function to create optimization analyzer."""
    return CostOptimizationAnalyzer(cost_tracker, logger)
