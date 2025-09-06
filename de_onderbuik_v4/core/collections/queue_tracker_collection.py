"""
Queue Tracker Collection - Job Status Tracking

Purpose:
    Tracks job status for the enrichment queue, providing
    visibility into background processing and job lifecycle.

Critical Components:
    - QueueTrackerCollection: Job status storage
    - JobTracking: Job lifecycle tracking
    - QueueMetrics: Queue performance metrics

Navigation Guide:
    1. Job status model (lines 40-100)
    2. Status tracking (lines 101-180)
    3. Queue metrics (lines 181-250)

Design Decisions:
    - Separate from actual queue for persistence
    - Track complete job history
    - Monitor queue health metrics
    - Trade-off: Duplication vs observability

Dependencies:
    - Used by: Queue system, monitoring
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    tracker = QueueTrackerCollection(db_manager)

    await tracker.track_job(
        job_id="job_123",
        job_type="enrichment",
        status="processing"
    )

    metrics = await tracker.get_queue_metrics()

Performance Notes:
    - Status update: <20ms
    - Metrics query: <100ms
    - History retrieval: <50ms
"""

from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass
import json

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# JOB STATUS MODELS
# ============================================================================

class JobStatusEnum(str, Enum):
    """Job lifecycle states."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    DEAD_LETTER = "dead_letter"

@dataclass
class JobTracking:
    """Job tracking information."""
    job_id: str
    job_type: str  # extraction, enrichment, etc.
    status: JobStatusEnum

    # Lifecycle timestamps
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Job details
    input_data: Dict[str, Any] = None
    output_data: Dict[str, Any] = None
    error: Optional[str] = None

    # Performance
    processing_time_ms: Optional[float] = None
    retry_count: int = 0

    # Cost tracking
    cost: float = 0.0

    # Related entities
    organizer_id: Optional[str] = None
    event_id: Optional[str] = None

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "processing_time_ms": self.processing_time_ms,
            "retry_count": self.retry_count,
            "cost": self.cost,
            "organizer_id": self.organizer_id,
            "event_id": self.event_id,
            "has_error": self.error is not None
        }

    def to_document(self) -> str:
        """Serialize job data."""
        data = {
            "input": self.input_data,
            "output": self.output_data,
            "error": self.error
        }
        return json.dumps(data, default=str)

@dataclass
class QueueMetrics:
    """Queue performance metrics."""
    total_jobs: int = 0
    pending_jobs: int = 0
    processing_jobs: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0

    avg_processing_time_ms: float = 0
    avg_queue_time_ms: float = 0

    success_rate: float = 0
    retry_rate: float = 0

    total_cost: float = 0

# ============================================================================
# QUEUE TRACKER COLLECTION
# ============================================================================

class QueueTrackerCollection:
    """
    Tracks job status for observability and debugging.

    Maintains complete job history and queue metrics
    for monitoring background processing performance.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize queue tracker."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "enrichment_queue"

    async def initialize(self):
        """Initialize collection."""
        self.collection = await self.db_manager.get_collection(self.collection_name)
        logger.info("Queue tracker collection initialized")

    async def track_job(self,
                       job_id: str,
                       job_type: str,
                       status: JobStatusEnum,
                       input_data: Optional[Dict] = None,
                       output_data: Optional[Dict] = None,
                       error: Optional[str] = None,
                       cost: float = 0.0,
                       organizer_id: Optional[str] = None,
                       event_id: Optional[str] = None) -> bool:
        """
        Track or update job status.

        @param job_id: Unique job identifier
        @param job_type: Type of job
        @param status: Current status
        @param input_data: Job input
        @param output_data: Job output
        @param error: Error message if failed
        @param cost: Processing cost
        @param organizer_id: Related organizer
        @param event_id: Related event
        @return: Success status
        """
        try:
            # Check if job exists
            existing = await self.collection.get(
                ids=[job_id],
                include=["metadatas", "documents"]
            )

            if existing.ids:
                # Update existing job
                metadata = existing.metadatas[0]
                doc_data = json.loads(existing.documents[0])

                # Update timestamps based on status
                if status == JobStatusEnum.PROCESSING and not metadata.get("started_at"):
                    metadata["started_at"] = datetime.now().isoformat()

                if status in [JobStatusEnum.COMPLETED, JobStatusEnum.FAILED]:
                    metadata["completed_at"] = datetime.now().isoformat()

                    # Calculate processing time
                    if metadata.get("started_at"):
                        started = datetime.fromisoformat(metadata["started_at"])
                        processing_time = (datetime.now() - started).total_seconds() * 1000
                        metadata["processing_time_ms"] = processing_time

                metadata["status"] = status.value
                metadata["cost"] = cost

                if error:
                    doc_data["error"] = error
                    metadata["has_error"] = True

                if output_data:
                    doc_data["output"] = output_data

                await self.collection.update(
                    ids=[job_id],
                    metadatas=[metadata],
                    documents=[json.dumps(doc_data, default=str)]
                )

            else:
                # Create new job tracking
                job = JobTracking(
                    job_id=job_id,
                    job_type=job_type,
                    status=status,
                    created_at=datetime.now(),
                    input_data=input_data,
                    output_data=output_data,
                    error=error,
                    cost=cost,
                    organizer_id=organizer_id,
                    event_id=event_id
                )

                if status == JobStatusEnum.PROCESSING:
                    job.started_at = datetime.now()

                await self.collection.add(
                    ids=[job.job_id],
                    documents=[job.to_document()],
                    metadatas=[job.to_metadata()]
                )

            logger.info(
                f"Job tracked: {job_id}",
                extra={
                    "job_id": job_id,
                    "status": status.value,
                    "type": job_type
                }
            )

            return True

        except Exception as e:
            logger.error(f"Failed to track job {job_id}: {e}")
            return False

    async def get_job_status(self, job_id: str) -> Optional[JobTracking]:
        """Get job status by ID."""
        try:
            result = await self.collection.get(
                ids=[job_id],
                include=["metadatas", "documents"]
            )

            if not result.ids:
                return None

            # Reconstruct JobTracking from stored data
            metadata = result.metadatas[0]
            doc_data = json.loads(result.documents[0])

            job = JobTracking(
                job_id=metadata["job_id"],
                job_type=metadata["job_type"],
                status=JobStatusEnum(metadata["status"]),
                created_at=datetime.fromisoformat(metadata["created_at"]),
                started_at=datetime.fromisoformat(metadata["started_at"]) if metadata.get("started_at") else None,
                completed_at=datetime.fromisoformat(metadata["completed_at"]) if metadata.get("completed_at") else None,
                input_data=doc_data.get("input"),
                output_data=doc_data.get("output"),
                error=doc_data.get("error"),
                processing_time_ms=metadata.get("processing_time_ms"),
                retry_count=metadata.get("retry_count", 0),
                cost=metadata.get("cost", 0.0),
                organizer_id=metadata.get("organizer_id"),
                event_id=metadata.get("event_id")
            )

            return job

        except Exception as e:
            logger.error(f"Failed to get job status {job_id}: {e}")
            return None

    async def get_queue_metrics(self, hours: int = 24) -> QueueMetrics:
        """
        Get queue performance metrics.

        @param hours: Hours to look back
        @return: Queue metrics
        """
        start_time = datetime.now() - timedelta(hours=hours)

        results = await self.collection.get(
            where={
                "created_at": {"$gte": start_time.isoformat()}
            },
            include=["metadatas"]
        )

        metrics = QueueMetrics()

        if results.ids:
            metrics.total_jobs = len(results.ids)

            processing_times = []
            queue_times = []
            retry_count = 0

            for metadata in results.metadatas:
                status = metadata["status"]

                if status == JobStatusEnum.PENDING.value:
                    metrics.pending_jobs += 1
                elif status == JobStatusEnum.PROCESSING.value:
                    metrics.processing_jobs += 1
                elif status == JobStatusEnum.COMPLETED.value:
                    metrics.completed_jobs += 1
                elif status == JobStatusEnum.FAILED.value:
                    metrics.failed_jobs += 1

                if metadata.get("processing_time_ms"):
                    processing_times.append(metadata["processing_time_ms"])

                if metadata.get("retry_count", 0) > 0:
                    retry_count += 1

                metrics.total_cost += metadata.get("cost", 0)

            # Calculate averages
            if processing_times:
                metrics.avg_processing_time_ms = sum(processing_times) / len(processing_times)

            total_finished = metrics.completed_jobs + metrics.failed_jobs
            if total_finished > 0:
                metrics.success_rate = (metrics.completed_jobs / total_finished) * 100

            if metrics.total_jobs > 0:
                metrics.retry_rate = (retry_count / metrics.total_jobs) * 100

        return metrics

    async def get_jobs_by_organizer(self, 
                                   organizer_id: str, 
                                   limit: int = 50) -> List[JobTracking]:
        """
        Get recent jobs for an organizer.

        @param organizer_id: Organizer identifier
        @param limit: Maximum jobs to return
        @return: List of job tracking objects
        """
        results = await self.collection.get(
            where={"organizer_id": organizer_id},
            include=["metadatas", "documents"],
            limit=limit
        )

        jobs = []
        if results.ids:
            for i, metadata in enumerate(results.metadatas):
                doc_data = json.loads(results.documents[i])
                
                job = JobTracking(
                    job_id=metadata["job_id"],
                    job_type=metadata["job_type"],
                    status=JobStatusEnum(metadata["status"]),
                    created_at=datetime.fromisoformat(metadata["created_at"]),
                    started_at=datetime.fromisoformat(metadata["started_at"]) if metadata.get("started_at") else None,
                    completed_at=datetime.fromisoformat(metadata["completed_at"]) if metadata.get("completed_at") else None,
                    input_data=doc_data.get("input"),
                    output_data=doc_data.get("output"),
                    error=doc_data.get("error"),
                    processing_time_ms=metadata.get("processing_time_ms"),
                    retry_count=metadata.get("retry_count", 0),
                    cost=metadata.get("cost", 0.0),
                    organizer_id=metadata.get("organizer_id"),
                    event_id=metadata.get("event_id")
                )
                jobs.append(job)

        # Sort by created_at descending (most recent first)
        jobs.sort(key=lambda x: x.created_at, reverse=True)
        return jobs
