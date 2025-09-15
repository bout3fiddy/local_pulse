# core/contracts/queue.py

"""
Queue and worker contracts - reliable async processing.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class JobStatus(Enum):
    """Job processing status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    DEAD_LETTER = "dead_letter"

class JobPriority(Enum):
    """Job priority for queue ordering."""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3

@dataclass
class Job:
    """Queued job with metadata."""
    id: str
    type: str  # "poster_ingestion", "enrichment", etc.
    payload: dict[str, Any]
    status: JobStatus
    priority: JobPriority
    correlation_id: str

    # Retry logic
    retry_count: int = 0
    max_retries: int = 3

    # Timing
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Cost tracking
    estimated_cost_usd: float = 0.0
    actual_cost_usd: float = 0.0

    # Error handling
    error_message: Optional[str] = None

    @property
    def can_retry(self) -> bool:
        """Check if job can be retried."""
        return self.retry_count < self.max_retries

class QueueService(ABC):
    """Abstract queue service contract."""

    @abstractmethod
    async def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        priority: JobPriority = JobPriority.NORMAL,
        correlation_id: str = ""
    ) -> Job:
        """
        Add job to queue.

        MUST be non-blocking.
        MUST return immediately with job ID.
        MUST handle serialization.
        """
        pass

    @abstractmethod
    async def dequeue(
        self,
        worker_id: str,
        job_types: list[str]
    ) -> Optional[Job]:
        """
        Get next job for processing.

        MUST respect priority ordering.
        MUST mark job as processing atomically.
        MUST handle worker failures (timeout-based release).
        """
        pass

    @abstractmethod
    async def complete(
        self,
        job_id: str,
        result: Any,
        actual_cost_usd: float = 0.0
    ) -> None:
        """Mark job as completed with result."""
        pass

    @abstractmethod
    async def fail(
        self,
        job_id: str,
        error: str,
        retry: bool = True
    ) -> None:
        """
        Mark job as failed.

        MUST handle retry logic if retry=True.
        MUST move to dead letter queue after max retries.
        """
        pass

class Worker(ABC):
    """Abstract worker contract."""

    @abstractmethod
    async def process(
        self,
        job: Job
    ) -> Any:
        """
        Process a single job.

        MUST be idempotent (safe to retry).
        MUST track costs.
        MUST handle partial failures gracefully.
        """
        pass

    @abstractmethod
    async def health_check(self) -> dict[str, str]:
        """Check worker health and capacity."""
        pass
