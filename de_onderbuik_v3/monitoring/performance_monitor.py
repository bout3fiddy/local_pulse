"""
Performance monitoring for query pipeline.
Tracks timing, identifies bottlenecks.
"""
from datetime import datetime
from typing import Dict, Any, List
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

@dataclass
class OperationMetrics:
    """Metrics for a single operation."""
    name: str
    start_time: datetime
    end_time: datetime = None
    duration_ms: int = 0
    success: bool = True
    metadata: Dict = field(default_factory=dict)

class PerformanceMonitor:
    """
    Contract: Track and report pipeline performance.
    Observable: Provides detailed timing breakdowns.
    """

    def __init__(self):
        self.operations: List[OperationMetrics] = []
        self.thresholds = {
            "classify_query": 500,      # ms
            "search": 2000,
            "context_assembly": 1000,
            "response_generation": 3000,
            "total": 5000
        }

    def start_operation(self, name: str, **metadata) -> OperationMetrics:
        """Start tracking an operation."""
        op = OperationMetrics(
            name=name,
            start_time=datetime.now(),
            metadata=metadata
        )
        self.operations.append(op)
        return op

    def end_operation(self, operation: OperationMetrics, success: bool = True):
        """Complete tracking an operation."""
        operation.end_time = datetime.now()
        operation.duration_ms = int(
            (operation.end_time - operation.start_time).total_seconds() * 1000
        )
        operation.success = success

        # Check threshold
        threshold = self.thresholds.get(operation.name)
        if threshold and operation.duration_ms > threshold:
            logger.warning(
                f"⚠️ Operation '{operation.name}' took {operation.duration_ms}ms "
                f"(threshold: {threshold}ms)"
            )

    def get_summary(self) -> Dict[str, Any]:
        """Get performance summary."""
        if not self.operations:
            return {}

        total_ms = sum(op.duration_ms for op in self.operations)

        breakdown = {
            op.name: op.duration_ms
            for op in self.operations
        }

        return {
            "total_ms": total_ms,
            "breakdown": breakdown,
            "bottleneck": max(self.operations, key=lambda x: x.duration_ms).name,
            "threshold_violations": [
                op.name for op in self.operations
                if op.name in self.thresholds
                and op.duration_ms > self.thresholds[op.name]
            ]
        }
