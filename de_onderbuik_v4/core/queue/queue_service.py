"""
Queue Service - High-level Queue Interface

Purpose:
    Provides simple interface for queue operations with monitoring.
    Handles job lifecycle, retries, and dead letter queue.

Critical Components:
    - QueueService: Main service interface
    - JobProcessor: Handles job execution coordination
    - QueueMonitor: Tracks queue metrics

Navigation Guide:
    1. QueueService initialization (lines 30-60)
    2. Job submission methods (lines 61-150)
    3. Job status tracking (lines 151-200)
    4. Monitoring and metrics (lines 201-280)

Design Decisions:
    - Service layer abstracts queue implementation details
    - Automatic retry with exponential backoff
    - Dead letter queue for failed job analysis
    - Trade-off: Simplicity over advanced features (no job DAGs)

Dependencies:
    - Used by: API endpoints, background workers
    - Depends on: queue_manager.py, job_models.py
    - External: ChromaDB, Prometheus metrics

Example Usage:
    queue_service = QueueService()
    job_id = await queue_service.submit_extraction(
        content="poster text",
        mode="full",
        session_id="sess_123"
    )
    status = await queue_service.get_job_status(job_id)

Performance Notes:
    - Job submission: 10-20ms
    - Status check: 5ms (cached)
    - Queue depth query: 10ms
"""

import asyncio
import json
import time
from typing import Any, Optional

import chromadb

from ..contracts.queue import QueueService as QueueServiceInterface
from ..observability.metrics_implementation import MetricsCollector
from ..observability.rich_logger import get_rich_logger, ComprehensiveLogger, set_correlation_id
from .job_models import EnrichmentJob, ExtractionJob, Job, JobPriority, JobType, NotificationJob
from .queue_manager import QueueManager

# ============================================================================
# QUEUE SERVICE IMPLEMENTATION
# ============================================================================

class QueueService(QueueServiceInterface):
    """High-level interface for job queue operations."""

    def __init__(self, chromadb_client: chromadb.Client):
        """
        Initialize queue service.

        @param chromadb_client: ChromaDB client instance
        """
        self.queue_manager = QueueManager(chromadb_client)
        self.logger = get_rich_logger(__name__)
        self.metrics = MetricsCollector()
        
        self.logger.info("📋 Queue service initialized", 
                        extra={
                            "queue_manager": type(self.queue_manager).__name__,
                            "metrics_collector": type(self.metrics).__name__,
                            "chromadb_client": type(chromadb_client).__name__
                        })

    async def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        priority: JobPriority = JobPriority.NORMAL,
        correlation_id: str = ""
    ) -> Job:
        """
        Add job to queue (implements QueueService interface).

        @param job_type: Type of job (extraction, enrichment, etc.)
        @param payload: Job data
        @param priority: Job priority for ordering
        @param correlation_id: Request correlation ID
        @return: Created job
        """
        enqueue_start = time.time()
        
        # Set correlation ID for this operation
        if correlation_id:
            set_correlation_id(correlation_id)
        
        self.logger.info("📋 Enqueueing job", 
                        extra={
                            "job_type": job_type,
                            "priority": priority.value if hasattr(priority, 'value') else str(priority),
                            "payload_keys": list(payload.keys()) if payload else [],
                            "payload_size": len(str(payload)) if payload else 0,
                            "correlation_id": correlation_id
                        })
        
        # Create job based on type with detailed logging
        job_creation_start = time.time()
        if job_type == "extraction":
            job = ExtractionJob(
                content=payload.get("content", ""),
                content_type=payload.get("content_type", "text"),
                extraction_mode=payload.get("extraction_mode", "auto"),
                source_url=payload.get("source_url"),
                priority=priority,
                correlation_id=correlation_id
            )
            self.logger.info("📄 Extraction job created", 
                           extra={
                               "content_type": job.content_type,
                               "extraction_mode": job.extraction_mode,
                               "content_size": len(job.content),
                               "source_url": job.source_url
                           })
        elif job_type == "enrichment":
            job = EnrichmentJob(
                event_id=payload.get("event_id", ""),
                enrichment_targets=payload.get("enrichment_targets", ["venue", "entity"]),
                force_refresh=payload.get("force_refresh", False),
                preferred_sources=payload.get("preferred_sources", ["google_kg", "places", "tavily"]),
                budget_limit=payload.get("budget_limit", 0.10),
                priority=priority,
                correlation_id=correlation_id
            )
            self.logger.info("🔍 Enrichment job created", 
                           extra={
                               "event_id": job.event_id,
                               "enrichment_targets": job.enrichment_targets,
                               "force_refresh": job.force_refresh,
                               "preferred_sources": job.preferred_sources,
                               "budget_limit": job.budget_limit
                           })
        elif job_type == "notification":
            job = NotificationJob(
                notification_type=payload.get("notification_type", "websocket"),
                recipient=payload.get("recipient", ""),
                subject=payload.get("subject", ""),
                message=payload.get("message", ""),
                metadata=payload.get("metadata", {}),
                priority=priority,
                correlation_id=correlation_id
            )
            self.logger.info("🔔 Notification job created", 
                           extra={
                               "notification_type": job.notification_type,
                               "recipient": job.recipient,
                               "subject": job.subject,
                               "message_length": len(job.message),
                               "metadata": job.metadata
                           })
        else:
            # Generic job
            job = Job(
                type=job_type,
                payload=payload,
                priority=priority,
                correlation_id=correlation_id
            )
            self.logger.info("📦 Generic job created", 
                           extra={"job_type": job_type, "payload": payload})
        
        job_creation_duration = (time.time() - job_creation_start) * 1000
        self.logger.log_performance("job_creation", job_creation_duration)

        # Enqueue through manager with detailed logging
        manager_start = time.time()
        ComprehensiveLogger.log_job_processing(
            self.logger, job.id, job_type, payload, None, 0, True
        )
        
        await self.queue_manager.enqueue(job)
        manager_duration = (time.time() - manager_start) * 1000
        
        self.logger.log_performance("queue_manager_enqueue", manager_duration)

        # Track metrics (using existing metric methods)
        # Note: MetricsCollector doesn't have generic increment, using specific method
        if hasattr(self.metrics, 'ingestion_events'):
            self.metrics.record_ingestion(
                source=f"queue_{job_type}",
                event_count=1,
                duration_ms=0,  # Job submission is instant
                success=True,
                correlation_id=correlation_id
            )

        # Send immediate notification if session active
        if hasattr(job, 'session_id') and job.session_id:
            notification_start = time.time()
            await self._notify_job_submitted(job.session_id, job.id)
            notification_duration = (time.time() - notification_start) * 1000
            self.logger.log_performance("session_notification", notification_duration)

        total_enqueue_duration = (time.time() - enqueue_start) * 1000
        self.logger.log_performance("total_enqueue", total_enqueue_duration)
        
        self.logger.info("✅ Job successfully enqueued", 
                        extra={
                            "job_id": job.id,
                            "job_type": job_type,
                            "priority": priority.value if hasattr(priority, 'value') else str(priority),
                            "total_duration_ms": total_enqueue_duration,
                            "expires_at": job.expires_at.isoformat(),
                            "estimated_processing_time": self._estimate_processing_time(job_type)
                        })

        return job

    def _estimate_processing_time(self, job_type: str) -> int:
        """Estimate processing time in seconds for different job types."""
        estimates = {
            "extraction": 30,
            "enrichment": 60,
            "notification": 5,
            "analytics": 10
        }
        return estimates.get(job_type, 30)

    async def dequeue(
        self,
        worker_id: str,
        job_types: list[str]
    ) -> Optional[Job]:
        """
        Get next job for processing (implements QueueService interface).

        @param worker_id: ID of worker requesting job
        @param job_types: Types of jobs this worker can handle
        @return: Next job to process or None
        """
        dequeue_start = time.time()
        
        self.logger.info("🔍 Worker requesting job", 
                        extra={
                            "worker_id": worker_id,
                            "job_types_requested": job_types,
                            "job_types_count": len(job_types)
                        })
        
        # Get jobs from manager - it handles one job at a time for simplicity
        for job_type_str in job_types:
            try:
                job_type_start = time.time()
                job_type = JobType(job_type_str)
                
                self.logger.debug(f"🔍 Checking queue for {job_type_str} jobs", 
                                 extra={"worker_id": worker_id, "job_type": job_type_str})
                
                jobs = await self.queue_manager.dequeue(job_type=job_type, count=1)
                job_type_duration = (time.time() - job_type_start) * 1000
                
                if jobs:
                    job = jobs[0]
                    # Set worker context
                    job.worker_id = worker_id

                    self.logger.info(
                        "✅ Job dequeued by worker",
                        extra={
                            "job_id": job.id,
                            "worker_id": worker_id,
                            "job_type": str(job.type),
                            "job_priority": job.priority.value if hasattr(job.priority, 'value') else str(job.priority),
                            "job_created_at": job.created_at.isoformat(),
                            "job_correlation_id": job.correlation_id,
                            "dequeue_duration_ms": job_type_duration,
                            "queue_wait_time_ms": (time.time() - job.created_at.timestamp()) * 1000
                        }
                    )
                    
                    total_dequeue_duration = (time.time() - dequeue_start) * 1000
                    self.logger.log_performance("job_dequeue", total_dequeue_duration)
                    
                    return job
                else:
                    self.logger.debug(f"🔍 No {job_type_str} jobs available", 
                                     extra={
                                         "worker_id": worker_id, 
                                         "job_type": job_type_str,
                                         "check_duration_ms": job_type_duration
                                     })
                    
            except ValueError:
                # Skip invalid job types
                self.logger.warning(f"⚠️ Invalid job type requested: {job_type_str}", 
                                   extra={"worker_id": worker_id, "invalid_job_type": job_type_str})
                continue

        total_dequeue_duration = (time.time() - dequeue_start) * 1000
        self.logger.info("🔍 No jobs available for worker", 
                        extra={
                            "worker_id": worker_id,
                            "job_types_checked": job_types,
                            "total_check_duration_ms": total_dequeue_duration
                        })
        
        return None

    async def complete(
        self,
        job_id: str,
        result: Any,
        actual_cost_usd: float = 0.0
    ) -> None:
        """
        Mark job as completed with result (implements QueueService interface).

        @param job_id: Job ID to complete
        @param result: Job execution result
        @param actual_cost_usd: Actual cost of job execution
        """
        await self.queue_manager.complete_job(job_id, result)

        # Track metrics - record as ingestion completion
        if hasattr(self.metrics, 'record_ingestion'):
            self.metrics.record_ingestion(
                source="queue_completion",
                event_count=1,
                duration_ms=0,
                success=True,
                correlation_id=""
            )

        self.logger.info(
            f"Job completed: {job_id}",
            extra={
                "job_id": job_id,
                "cost_usd": actual_cost_usd
            }
        )

    async def fail(
        self,
        job_id: str,
        error: str,
        retry: bool = True
    ) -> None:
        """
        Mark job as failed (implements QueueService interface).

        @param job_id: Job ID that failed
        @param error: Error message
        @param retry: Whether to retry the job
        """
        await self.queue_manager.fail_job(job_id, error, retry)

        # Track metrics - record as failed ingestion
        if hasattr(self.metrics, 'record_ingestion'):
            self.metrics.record_ingestion(
                source="queue_failure",
                event_count=1,
                duration_ms=0,
                success=False,
                correlation_id=""
            )

    # ============================================================================
    # HIGH-LEVEL CONVENIENCE METHODS
    # ============================================================================

    async def submit_extraction(self,
                               content: str,
                               content_type: str = "text",
                               mode: str = "auto",
                               session_id: Optional[str] = None,
                               organizer_id: Optional[str] = None) -> str:
        """
        Submit extraction job to queue.

        @param content: Text or image content to extract
        @param content_type: "text" or "image"
        @param mode: Extraction mode (pattern/hybrid/full)
        @param session_id: Session context
        @param organizer_id: Organizer if applicable
        @return: Job ID for tracking
        """
        job = await self.enqueue(
            job_type="extraction",
            payload={
                "content": content,
                "content_type": content_type,
                "extraction_mode": mode,
                "session_id": session_id,
                "organizer_id": organizer_id
            },
            priority=JobPriority.HIGH if organizer_id else JobPriority.NORMAL
        )

        return job.id

    async def submit_enrichment(self,
                               event_id: str,
                               targets: list[str] = None,
                               force_refresh: bool = False) -> str:
        """
        Submit enrichment job to queue.

        @param event_id: Event to enrich
        @param targets: What to enrich (venue/entity/related)
        @param force_refresh: Bypass cache
        @return: Job ID
        """
        if targets is None:
            targets = ["venue", "entity"]
        job = await self.enqueue(
            job_type="enrichment",
            payload={
                "event_id": event_id,
                "enrichment_targets": targets,
                "force_refresh": force_refresh
            },
            priority=JobPriority.LOW  # Background task
        )

        return job.id

    async def get_job_status(self, job_id: str) -> dict[str, Any]:
        """
        Get current job status.

        @param job_id: Job to check
        @return: Status dict with job details
        """
        # Get from queue manager
        try:
            result = self.queue_manager.job_queue.get(
                ids=[job_id],
                include=["metadatas"]
            )

            if not result['ids']:
                return {
                    "status": "not_found",
                    "message": "Job not found or expired"
                }

            metadata = result['metadatas'][0]

            # Normalize result payload to dict
            raw_result = metadata.get("result")
            parsed_result: dict[str, Any] = {}
            if isinstance(raw_result, dict):
                parsed_result = raw_result
            elif isinstance(raw_result, str) and raw_result:
                try:
                    parsed_result = json.loads(raw_result)
                except Exception:
                    parsed_result = {}

            return {
                "job_id": job_id,
                "status": metadata.get("status"),
                "type": metadata.get("type"),
                "created_at": metadata.get("created_at"),
                "started_at": metadata.get("started_at"),
                "completed_at": metadata.get("completed_at"),
                "retry_count": metadata.get("retry_count", 0),
                "error_message": metadata.get("error_message"),
                "result": parsed_result
            }

        except Exception as e:
            self.logger.error(f"Failed to get job status: {e}")
            return {
                "status": "error",
                "message": str(e)
            }

    async def cancel_job(self, job_id: str) -> bool:
        """
        Cancel pending job.

        @param job_id: Job to cancel
        @return: True if cancelled
        """
        try:
            self.queue_manager.job_queue.update(
                ids=[job_id],
                metadatas=[{"status": "cancelled"}]
            )

            self.logger.info(
                "Job cancelled",
                extra={"job_id": job_id}
            )

            return True

        except Exception as e:
            self.logger.error(f"Failed to cancel job: {e}")
            return False

    async def get_queue_stats(self) -> dict[str, Any]:
        """
        Get queue statistics.

        @return: Queue depth, processing rate, etc.
        """
        return await self.queue_manager.get_queue_stats()

    async def _notify_job_submitted(self, session_id: str, job_id: str):
        """Send notification that job was queued."""
        await self.enqueue(
            job_type="notification",
            payload={
                "notification_type": "websocket",
                "recipient": session_id,
                "subject": "Processing Started",
                "message": f"Your content is being processed. Job ID: {job_id}",
                "metadata": {"job_id": job_id}
            },
            priority=JobPriority.HIGH
        )

    def _get_cost_range(self, cost: float) -> str:
        """Get cost range for metrics."""
        if cost == 0:
            return "free"
        elif cost < 0.01:
            return "low"
        elif cost < 0.10:
            return "medium"
        else:
            return "high"

# ============================================================================
# QUEUE MONITORING
# ============================================================================

class QueueMonitor:
    """Monitor queue health and performance."""

    def __init__(self, queue_service: QueueService):
        self.queue_service = queue_service
        self.logger = get_rich_logger(__name__)

    async def monitor_loop(self):
        """Background monitoring task."""
        while True:
            try:
                stats = await self.queue_service.get_queue_stats()

                # Log if queues backing up
                if stats.get("pending", 0) > 100:
                    self.logger.warning(
                        "Queue depth high",
                        extra=stats
                    )

                # Check for stuck jobs
                if stats.get("processing", 0) > 0 and stats.get("completed", 0) == 0:
                    self.logger.error(
                        "Jobs stuck in processing",
                        extra=stats
                    )

                await asyncio.sleep(60)  # Check every minute

            except Exception as e:
                self.logger.error(f"Monitor error: {e}")
                await asyncio.sleep(60)
