"""
Cost Manager - API Usage Cost Tracking and Limits

Purpose:
    Tracks costs across all external services, enforces budget limits,
    and provides cost analytics for optimization.

Critical Components:
    - CostTracker: Real-time cost tracking
    - BudgetEnforcer: Prevents overspending
    - CostAnalytics: Usage patterns and optimization
    - AlertManager: Budget notifications

Navigation Guide:
    1. Start with check_budget() for pre-request validation
    2. See record_usage() for post-request cost tracking
    3. Check get_cost_breakdown() for analytics
    4. Review reset_daily_budget() for maintenance

Design Decisions:
    - Per-service and global limits
    - Daily budget reset at UTC midnight
    - Soft and hard limits with warnings
    - Trade-off: Features vs. cost control

Dependencies:
    - Used by: ServiceRegistry, all providers
    - Depends on: AnalyticsCollection for persistence
    - External: None

Example Usage:
    manager = CostManager(daily_limit=10.0)
    if await manager.check_budget("tavily", 0.008):
        # Execute API call
        await manager.record_usage("tavily", 0.008)

Performance Notes:
    - Budget check: <5ms
    - Usage recording: <10ms
    - Analytics generation: <100ms
    - Memory usage: ~100KB per day of tracking
"""

import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from collections import defaultdict
import json

from ..collections.analytics_collection import AnalyticsCollection
from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class CostRecord:
    """Individual cost record."""
    record_id: str
    service_name: str
    operation_type: str
    cost_usd: float
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ServiceBudget:
    """Budget tracking for a service."""
    service_name: str
    daily_limit: float
    current_spend: float = 0.0
    request_count: int = 0
    last_reset: datetime = field(default_factory=datetime.now)
    warnings_sent: int = 0

@dataclass
class CostSummary:
    """Cost summary for analytics."""
    total_cost_today: float
    cost_by_service: Dict[str, float]
    request_count_by_service: Dict[str, int]
    average_cost_per_request: Dict[str, float]
    budget_utilization: float
    projected_monthly_cost: float

# ============================================================================
# COST MANAGER
# ============================================================================

class CostManager:
    """
    Manages API usage costs and budget enforcement.
    
    Provides real-time cost tracking, budget enforcement,
    and cost analytics for external service optimization.
    """

    def __init__(self, 
                 daily_limit: float,
                 db_manager: Optional[ChromaDBManager] = None):
        """
        Initialize cost manager.
        
        @param daily_limit: Daily spending limit in USD
        @type daily_limit: float
        @param db_manager: Optional ChromaDB manager for persistence
        @type db_manager: Optional[ChromaDBManager]
        """
        self.daily_limit = daily_limit
        self.db_manager = db_manager
        self.analytics = AnalyticsCollection(db_manager) if db_manager else None
        
        # In-memory tracking
        self.service_budgets: Dict[str, ServiceBudget] = {}
        self.cost_records: List[CostRecord] = []
        self.current_spend = 0.0
        self.last_reset = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Alert thresholds
        self.warning_thresholds = [0.5, 0.8, 0.95]  # 50%, 80%, 95% of budget
        self.warnings_sent = set()
        
        self.initialized = False

    async def initialize(self) -> None:
        """
        Initialize cost manager.
        
        @raises ConnectionError: If analytics initialization fails
        """
        if not self.initialized:
            if self.analytics:
                await self.analytics.initialize()
            
            # Check if we need to reset budget (new day)
            await self._check_daily_reset()
            
            self.initialized = True
            logger.info(
                "Cost manager initialized",
                extra={
                    "daily_limit": self.daily_limit,
                    "current_spend": self.current_spend,
                    "last_reset": self.last_reset.isoformat()
                }
            )

    async def check_budget(self, service_name: str, estimated_cost: float) -> bool:
        """
        Check if operation is within budget.
        
        @param service_name: Name of the service
        @type service_name: str
        @param estimated_cost: Estimated cost of operation
        @type estimated_cost: float
        @return: Whether operation is within budget
        @rtype: bool
        """
        await self.initialize()
        
        # Check daily reset
        await self._check_daily_reset()

        # Check global budget
        if self.current_spend + estimated_cost > self.daily_limit:
            logger.warning(
                f"Global budget exceeded for {service_name}",
                extra={
                    "service": service_name,
                    "current_spend": self.current_spend,
                    "estimated_cost": estimated_cost,
                    "daily_limit": self.daily_limit
                }
            )
            return False

        # Check service-specific budget (if configured)
        service_budget = self.service_budgets.get(service_name)
        if service_budget:
            if service_budget.current_spend + estimated_cost > service_budget.daily_limit:
                logger.warning(
                    f"Service budget exceeded for {service_name}",
                    extra={
                        "service": service_name,
                        "service_spend": service_budget.current_spend,
                        "estimated_cost": estimated_cost,
                        "service_limit": service_budget.daily_limit
                    }
                )
                return False

        # Check budget warnings
        await self._check_budget_warnings(estimated_cost)

        return True

    async def record_usage(self, 
                         service_name: str, 
                         actual_cost: float,
                         operation_type: str = "enrichment",
                         metadata: Dict[str, Any] = None) -> str:
        """
        Record actual API usage cost.
        
        @param service_name: Name of the service
        @type service_name: str
        @param actual_cost: Actual cost incurred
        @type actual_cost: float
        @param operation_type: Type of operation
        @type operation_type: str
        @param metadata: Additional metadata
        @type metadata: Dict[str, Any]
        @return: Record ID
        @rtype: str
        """
        await self.initialize()

        # Create cost record
        record_id = f"cost_{service_name}_{int(datetime.now().timestamp())}"
        record = CostRecord(
            record_id=record_id,
            service_name=service_name,
            operation_type=operation_type,
            cost_usd=actual_cost,
            timestamp=datetime.now(),
            metadata=metadata or {}
        )

        # Update tracking
        self.cost_records.append(record)
        self.current_spend += actual_cost

        # Update service budget
        if service_name not in self.service_budgets:
            self.service_budgets[service_name] = ServiceBudget(
                service_name=service_name,
                daily_limit=self.daily_limit * 0.5  # 50% of global limit per service
            )
        
        service_budget = self.service_budgets[service_name]
        service_budget.current_spend += actual_cost
        service_budget.request_count += 1

        # Persist to analytics if available
        if self.analytics:
            await self.analytics.track_event(
                event_type="api_cost",
                data={
                    "service": service_name,
                    "cost_usd": actual_cost,
                    "operation_type": operation_type,
                    "cumulative_spend": self.current_spend,
                    "budget_utilization": self.current_spend / self.daily_limit
                }
            )

        # Limit in-memory records
        if len(self.cost_records) > 1000:
            self.cost_records = self.cost_records[-500:]

        logger.debug(
            f"Recorded cost: {service_name}",
            extra={
                "service": service_name,
                "cost_usd": actual_cost,
                "total_spend": self.current_spend,
                "budget_remaining": self.daily_limit - self.current_spend
            }
        )

        return record_id

    async def get_remaining_budget(self) -> float:
        """
        Get remaining daily budget.
        
        @return: Remaining budget in USD
        @rtype: float
        """
        await self.initialize()
        await self._check_daily_reset()
        return max(0.0, self.daily_limit - self.current_spend)

    async def get_total_cost_today(self) -> float:
        """
        Get total cost spent today.
        
        @return: Total cost in USD
        @rtype: float
        """
        await self.initialize()
        await self._check_daily_reset()
        return self.current_spend

    async def get_cost_breakdown(self) -> CostSummary:
        """
        Get comprehensive cost breakdown.
        
        @return: Cost summary and analytics
        @rtype: CostSummary
        """
        await self.initialize()
        await self._check_daily_reset()

        # Calculate cost by service
        cost_by_service = {}
        request_count_by_service = {}
        
        for service_name, budget in self.service_budgets.items():
            cost_by_service[service_name] = budget.current_spend
            request_count_by_service[service_name] = budget.request_count

        # Calculate average cost per request
        average_cost_per_request = {}
        for service_name, total_cost in cost_by_service.items():
            request_count = request_count_by_service.get(service_name, 0)
            if request_count > 0:
                average_cost_per_request[service_name] = total_cost / request_count
            else:
                average_cost_per_request[service_name] = 0.0

        # Project monthly cost (based on current daily spend)
        projected_monthly = self.current_spend * 30 if self.current_spend > 0 else 0.0

        return CostSummary(
            total_cost_today=self.current_spend,
            cost_by_service=cost_by_service,
            request_count_by_service=request_count_by_service,
            average_cost_per_request=average_cost_per_request,
            budget_utilization=self.current_spend / self.daily_limit,
            projected_monthly_cost=projected_monthly
        )

    async def set_service_budget(self, service_name: str, daily_limit: float) -> None:
        """
        Set budget limit for specific service.
        
        @param service_name: Service name
        @type service_name: str
        @param daily_limit: Daily limit in USD
        @type daily_limit: float
        """
        if service_name not in self.service_budgets:
            self.service_budgets[service_name] = ServiceBudget(
                service_name=service_name,
                daily_limit=daily_limit
            )
        else:
            self.service_budgets[service_name].daily_limit = daily_limit

        logger.info(
            f"Set budget for {service_name}: ${daily_limit}",
            extra={"service": service_name, "daily_limit": daily_limit}
        )

    async def reset_daily_budget(self) -> None:
        """
        Reset budget at midnight UTC.
        
        @return: None
        """
        logger.info(
            "Resetting daily budget",
            extra={
                "previous_spend": self.current_spend,
                "budget_utilization": self.current_spend / self.daily_limit
            }
        )

        # Archive today's costs if analytics available
        if self.analytics and self.cost_records:
            await self.analytics.track_event(
                event_type="daily_cost_summary",
                data={
                    "date": self.last_reset.date().isoformat(),
                    "total_cost": self.current_spend,
                    "budget_limit": self.daily_limit,
                    "utilization": self.current_spend / self.daily_limit,
                    "service_breakdown": {
                        service: budget.current_spend 
                        for service, budget in self.service_budgets.items()
                    }
                }
            )

        # Reset all counters
        self.current_spend = 0.0
        self.cost_records.clear()
        self.warnings_sent.clear()
        self.last_reset = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Reset service budgets
        for budget in self.service_budgets.values():
            budget.current_spend = 0.0
            budget.request_count = 0
            budget.warnings_sent = 0
            budget.last_reset = self.last_reset

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    async def _check_daily_reset(self) -> None:
        """Check if daily budget should be reset."""
        now = datetime.now(timezone.utc)
        current_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        
        if current_day > self.last_reset:
            await self.reset_daily_budget()

    async def _check_budget_warnings(self, estimated_cost: float) -> None:
        """Check and send budget warnings."""
        projected_spend = self.current_spend + estimated_cost
        utilization = projected_spend / self.daily_limit

        for threshold in self.warning_thresholds:
            if utilization >= threshold and threshold not in self.warnings_sent:
                await self._send_budget_warning(threshold, projected_spend)
                self.warnings_sent.add(threshold)

    async def _send_budget_warning(self, threshold: float, projected_spend: float) -> None:
        """Send budget warning notification."""
        warning_level = "WARNING" if threshold < 0.9 else "CRITICAL"
        
        logger.warning(
            f"Budget {warning_level}: {threshold*100:.0f}% of daily limit",
            extra={
                "threshold": threshold,
                "projected_spend": projected_spend,
                "daily_limit": self.daily_limit,
                "utilization": threshold,
                "warning_level": warning_level
            }
        )

        # Record warning in analytics
        if self.analytics:
            await self.analytics.track_event(
                event_type="budget_warning",
                data={
                    "threshold": threshold,
                    "current_spend": self.current_spend,
                    "projected_spend": projected_spend,
                    "daily_limit": self.daily_limit,
                    "warning_level": warning_level
                }
            )

    def get_service_stats(self, service_name: str) -> Dict[str, Any]:
        """
        Get statistics for specific service.
        
        @param service_name: Service name
        @type service_name: str
        @return: Service statistics
        @rtype: Dict[str, Any]
        """
        budget = self.service_budgets.get(service_name)
        if not budget:
            return {"error": f"No budget tracking for {service_name}"}

        return {
            "service_name": service_name,
            "current_spend": budget.current_spend,
            "daily_limit": budget.daily_limit,
            "request_count": budget.request_count,
            "average_cost": budget.current_spend / max(budget.request_count, 1),
            "budget_utilization": budget.current_spend / budget.daily_limit,
            "remaining_budget": budget.daily_limit - budget.current_spend
        }

    async def get_cost_optimization_suggestions(self) -> List[Dict[str, Any]]:
        """
        Generate cost optimization suggestions.
        
        @return: List of optimization suggestions
        @rtype: List[Dict[str, Any]]
        """
        suggestions = []
        
        # Analyze service usage patterns
        for service_name, budget in self.service_budgets.items():
            if budget.request_count == 0:
                continue

            avg_cost = budget.current_spend / budget.request_count
            utilization = budget.current_spend / budget.daily_limit

            # High cost per request
            if avg_cost > 0.05:
                suggestions.append({
                    "type": "high_cost_per_request",
                    "service": service_name,
                    "current_avg": avg_cost,
                    "suggestion": f"Consider caching more aggressively for {service_name}",
                    "potential_savings": avg_cost * budget.request_count * 0.3
                })

            # High utilization
            if utilization > 0.8:
                suggestions.append({
                    "type": "high_utilization",
                    "service": service_name,
                    "utilization": utilization,
                    "suggestion": f"Consider rate limiting {service_name} or increasing cache TTL",
                    "risk": "Budget exhaustion"
                })

            # Low utilization with high per-request cost
            if utilization < 0.1 and avg_cost > 0.02:
                suggestions.append({
                    "type": "inefficient_usage",
                    "service": service_name,
                    "utilization": utilization,
                    "avg_cost": avg_cost,
                    "suggestion": f"Consider using {service_name} only for high-value operations",
                    "potential_savings": budget.current_spend * 0.5
                })

        # Global budget suggestions
        global_utilization = self.current_spend / self.daily_limit
        if global_utilization > 0.9:
            suggestions.append({
                "type": "budget_critical",
                "utilization": global_utilization,
                "suggestion": "Consider implementing request queuing or user-based rate limiting",
                "risk": "Service shutdown due to budget exhaustion"
            })

        return suggestions

    async def export_cost_data(self, 
                             start_date: Optional[datetime] = None,
                             end_date: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Export cost data for analysis.
        
        @param start_date: Start date for export
        @type start_date: Optional[datetime]
        @param end_date: End date for export
        @type end_date: Optional[datetime]
        @return: Cost data export
        @rtype: Dict[str, Any]
        """
        if not end_date:
            end_date = datetime.now()
        if not start_date:
            start_date = end_date - timedelta(days=7)

        # Filter records by date range
        filtered_records = [
            record for record in self.cost_records
            if start_date <= record.timestamp <= end_date
        ]

        # Group by service and day
        daily_costs = defaultdict(lambda: defaultdict(float))
        service_totals = defaultdict(float)
        
        for record in filtered_records:
            day_key = record.timestamp.date().isoformat()
            daily_costs[day_key][record.service_name] += record.cost_usd
            service_totals[record.service_name] += record.cost_usd

        return {
            "export_period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            },
            "summary": {
                "total_cost": sum(service_totals.values()),
                "total_requests": len(filtered_records),
                "average_cost_per_request": sum(service_totals.values()) / max(len(filtered_records), 1),
                "services_used": len(service_totals)
            },
            "daily_breakdown": dict(daily_costs),
            "service_totals": dict(service_totals),
            "records": [
                {
                    "service": r.service_name,
                    "cost": r.cost_usd,
                    "timestamp": r.timestamp.isoformat(),
                    "operation": r.operation_type
                }
                for r in filtered_records
            ]
        }
