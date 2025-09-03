# core/contracts/monitoring.py

"""
Monitoring contracts - operational clarity as a feature.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

class MetricType(Enum):
    """Types of metrics to track."""
    COUNTER = "counter"      # Monotonic increase
    GAUGE = "gauge"          # Point-in-time value
    HISTOGRAM = "histogram"  # Distribution of values
    SUMMARY = "summary"      # Statistical summary

@dataclass
class Metric:
    """Individual metric data point."""
    name: str
    type: MetricType
    value: float
    labels: Dict[str, str]  # e.g., {"service": "search", "status": "success"}
    timestamp: datetime = field(default_factory=datetime.now)

@dataclass
class HealthStatus:
    """Component health status."""
    component: str
    status: str  # "healthy", "degraded", "unhealthy"
    latency_ms: float
    error_rate: float
    details: Dict[str, Any]
    checked_at: datetime = field(default_factory=datetime.now)

    @property
    def is_healthy(self) -> bool:
        return self.status == "healthy"

class MetricsCollector(ABC):
    """Abstract metrics collection contract."""

    @abstractmethod
    def record(
        self,
        metric: Metric
    ) -> None:
        """
        Record a metric.

        MUST be non-blocking.
        MUST handle high volume (10k+ per second).
        MUST support Prometheus format.
        """
        pass

    @abstractmethod
    def increment(
        self,
        name: str,
        labels: Dict[str, str] = None,
        value: float = 1.0
    ) -> None:
        """Increment a counter metric."""
        pass

    @abstractmethod
    def observe(
        self,
        name: str,
        value: float,
        labels: Dict[str, str] = None
    ) -> None:
        """Observe a value for histogram/summary."""
        pass

class CostTracker(ABC):
    """Abstract cost tracking contract."""

    @abstractmethod
    def track_operation(
        self,
        operation: str,
        cost_usd: float,
        correlation_id: str = "",
        metadata: Dict[str, Any] = None
    ) -> None:
        """
        Track cost of an operation.

        MUST aggregate by operation type.
        MUST support real-time alerting.
        MUST maintain hourly/daily rollups.
        """
        pass

    @abstractmethod
    async def get_cost_summary(
        self,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Get cost summary.

        Returns: {
            "total": float,
            "by_operation": Dict[str, float],
            "by_hour": List[float],
            "projection_daily": float
        }
        """
        pass

    @abstractmethod
    async def check_budget(
        self,
        operation: str,
        estimated_cost: float
    ) -> bool:
        """
        Check if operation is within budget.

        MUST check hourly and daily limits.
        MUST consider current burn rate.

        Returns: True if within budget.
        """
        pass
