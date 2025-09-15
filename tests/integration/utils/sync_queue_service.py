"""
Synchronous Queue Service - Immediate Job Processing for Integration Tests

Purpose:
    Provides synchronous job processing for integration tests by extending
    the production QueueService and processing jobs immediately after queueing.

Critical Components:
    - SyncQueueService: Extends QueueService with immediate processing
    - JobProcessor: Processes extraction and enrichment jobs synchronously
    - ResultTracker: Tracks completed job results for verification

Navigation Guide:
    1. submit_extraction() - Queues and processes extraction jobs immediately
    2. submit_enrichment() - Queues and processes enrichment jobs immediately
    3. _process_extraction_immediately() - Direct extraction worker invocation
    4. _process_enrichment_immediately() - Direct enrichment worker invocation

Design Decisions:
    - Extends production QueueService (no code duplication)
    - Uses real extraction and enrichment workers
    - Processes jobs synchronously for test predictability
    - Trade-off: Test complexity vs. production code purity

Dependencies:
    - Extends: QueueService
    - Uses: ExtractionWorker, EnrichmentWorker
    - External: ChromaDB, OpenRouter (via workers)
"""

import asyncio
from typing import Optional, Dict, Any

from de_onderbuik_v4.core.queue.queue_service import QueueService
from de_onderbuik_v4.core.queue.job_models import ExtractionJob, EnrichmentJob
from de_onderbuik_v4.workers.extraction_worker import ExtractionWorker
from de_onderbuik_v4.workers.enrichment_worker import EnrichmentWorker
from de_onderbuik_v4.workers.base_worker import WorkerContext
from de_onderbuik_v4.core.observability.rich_logger import get_rich_logger


class SyncQueueService(QueueService):
    """
    Test queue service that processes jobs immediately.
    
    Extends production QueueService to add synchronous processing
    without modifying production code.
    """

    def __init__(self, chromadb_client):
        """Initialize sync queue service."""
        super().__init__(chromadb_client)
        self.logger = get_rich_logger(__name__)
        self.processed_jobs = {}
        
        # Initialize worker context for immediate processing
        self.worker_context = WorkerContext(
            worker_id="test_integration_worker",
            queue_service=self,
            chromadb_client=chromadb_client
        )
        
        # Initialize workers
        self.extraction_worker = ExtractionWorker(self.worker_context)
        self.enrichment_worker = EnrichmentWorker(self.worker_context)
        
        self.logger.info("🧪 SyncQueueService initialized for integration tests")

    def _safe_log_performance(self, operation: str, duration: float):
        """Safe performance logging that handles different logger types."""
        try:
            if hasattr(self.logger, 'log_performance'):
                self.logger.log_performance(operation, duration)
            else:
                self.logger.info(f"⏱️ {operation}: {duration:.1f}ms")
        except Exception:
            # Fallback to basic logging
            print(f"⏱️ {operation}: {duration:.1f}ms")

    async def enqueue(self, job_type: str, payload: dict, priority=None, correlation_id: str = "") -> any:
        """Override enqueue to handle logging compatibility."""
        import time
        
        # Create job without problematic logging
        if job_type == "extraction":
            from de_onderbuik_v4.core.queue.job_models import ExtractionJob, JobPriority
            job = ExtractionJob(
                content=payload.get("content", ""),
                content_type=payload.get("content_type", "text"),
                extraction_mode=payload.get("extraction_mode", "auto"),
                source_url=payload.get("source_url"),
                priority=priority or JobPriority.HIGH,
                correlation_id=correlation_id
            )
        elif job_type == "enrichment":
            from de_onderbuik_v4.core.queue.job_models import EnrichmentJob, JobPriority
            job = EnrichmentJob(
                event_id=payload.get("event_id", ""),
                enrichment_targets=payload.get("enrichment_targets", ["venue", "entity"]),
                force_refresh=payload.get("force_refresh", False),
                preferred_sources=payload.get("preferred_sources", ["google_kg", "places", "tavily"]),
                budget_limit=payload.get("budget_limit", 0.10),
                priority=priority or JobPriority.NORMAL,
                correlation_id=correlation_id
            )
        else:
            # Use parent method for other job types
            return await super().enqueue(job_type, payload, priority, correlation_id)

        # Enqueue through manager directly
        await self.queue_manager.enqueue(job)
        
        self.logger.info(f"✅ Job {job_type} queued: {job.id}")
        return job

    async def submit_extraction(self,
                               content: str,
                               content_type: str = "text",
                               mode: str = "auto",
                               session_id: Optional[str] = None,
                               organizer_id: Optional[str] = None) -> str:
        """
        Submit extraction job and process immediately.
        
        @param content: Text or image content to extract
        @param content_type: "text" or "image"
        @param mode: Extraction mode
        @param session_id: Session context
        @param organizer_id: Organizer if applicable
        @return: Job ID for tracking
        """
        # First, queue normally using parent class
        job_id = await super().submit_extraction(
            content=content,
            content_type=content_type,
            mode=mode,
            session_id=session_id,
            organizer_id=organizer_id
        )
        
        self.logger.info(
            f"🔄 Processing extraction job immediately: {job_id}",
            extra={
                "job_id": job_id,
                "content_type": content_type,
                "mode": mode,
                "content_size": len(str(content))
            }
        )
        
        # Process immediately
        await self._process_extraction_immediately(job_id)
        
        return job_id

    async def submit_enrichment(self,
                               event_id: str,
                               targets: list[str] = None,
                               force_refresh: bool = False) -> str:
        """
        Submit enrichment job and process immediately.
        
        @param event_id: Event to enrich
        @param targets: What to enrich (venue/entity/related)
        @param force_refresh: Bypass cache
        @return: Job ID
        """
        # First, queue normally using parent class
        job_id = await super().submit_enrichment(
            event_id=event_id,
            targets=targets,
            force_refresh=force_refresh
        )
        
        self.logger.info(
            f"🔄 Processing enrichment job immediately: {job_id}",
            extra={
                "job_id": job_id,
                "event_id": event_id,
                "targets": targets or ["venue", "entity"]
            }
        )
        
        # Process immediately
        await self._process_enrichment_immediately(job_id)
        
        return job_id

    async def _process_extraction_immediately(self, job_id: str):
        """Process extraction job immediately using real worker."""
        try:
            # Dequeue the job we just submitted using queue manager directly
            from de_onderbuik_v4.core.queue.job_models import JobType
            jobs = await self.queue_manager.dequeue(
                job_type=JobType.EXTRACTION,
                count=1
            )
            
            for job in jobs:
                if job.id == job_id:
                    self.logger.info(
                        f"🎯 Processing extraction job: {job_id}",
                        extra={"job_id": job_id, "job_type": job.type}
                    )
                    
                    # Process with real extraction worker
                    result = await self.extraction_worker.process(job)
                    
                    # Store result
                    self.processed_jobs[job_id] = result
                    
                    # Mark as complete
                    if result.get("status") == "completed":
                        await self.complete(job_id, result)
                        
                        self.logger.info(
                            f"✅ Extraction job completed: {job_id}",
                            extra={
                                "job_id": job_id,
                                "event_id": result.get("event_id"),
                                "confidence": result.get("confidence")
                            }
                        )
                    else:
                        await self.fail(job_id, result.get("error", "Unknown error"))
                        
                        self.logger.error(
                            f"❌ Extraction job failed: {job_id}",
                            extra={"job_id": job_id, "error": result.get("error")}
                        )
                    
                    break
                    
        except Exception as e:
            self.logger.error(
                f"❌ Immediate extraction processing failed: {job_id} - {e}",
                extra={"job_id": job_id, "error": str(e)}
            )

    async def _process_enrichment_immediately(self, job_id: str):
        """Process enrichment job immediately using real worker."""
        try:
            # Dequeue the job we just submitted using queue manager directly
            from de_onderbuik_v4.core.queue.job_models import JobType
            jobs = await self.queue_manager.dequeue(
                job_type=JobType.ENRICHMENT,
                count=1
            )
            
            for job in jobs:
                if job.id == job_id:
                    self.logger.info(
                        f"🎯 Processing enrichment job: {job_id}",
                        extra={"job_id": job_id, "event_id": getattr(job, 'event_id', 'unknown')}
                    )
                    
                    # Process with real enrichment worker
                    result = await self.enrichment_worker.process(job)
                    
                    # Store result
                    self.processed_jobs[job_id] = result
                    
                    # Mark as complete
                    if result.get("status") == "completed":
                        await self.complete(job_id, result)
                        
                        self.logger.info(
                            f"✅ Enrichment job completed: {job_id}",
                            extra={
                                "job_id": job_id,
                                "event_id": getattr(job, 'event_id', 'unknown'),
                                "enrichment_fields": result.get("enrichment_fields", 0)
                            }
                        )
                    else:
                        await self.fail(job_id, result.get("error", "Unknown error"))
                        
                        self.logger.error(
                            f"❌ Enrichment job failed: {job_id}",
                            extra={"job_id": job_id, "error": result.get("error")}
                        )
                    
                    break
                    
        except Exception as e:
            self.logger.error(
                f"❌ Immediate enrichment processing failed: {job_id} - {e}",
                extra={"job_id": job_id, "error": str(e)}
            )

    def get_job_result(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get result for completed job."""
        return self.processed_jobs.get(job_id)

    async def wait_for_job_completion(self, job_id: str, timeout: int = 10) -> Optional[Dict[str, Any]]:
        """
        Wait for job completion (jobs are processed immediately, so this returns quickly).
        
        @param job_id: Job ID to wait for
        @param timeout: Maximum wait time (unused in sync mode)
        @return: Job result if completed
        """
        # In sync mode, jobs are processed immediately
        return self.get_job_result(job_id)
