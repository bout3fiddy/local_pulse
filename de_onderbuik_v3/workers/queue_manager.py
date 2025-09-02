"""
Job queue management for background processing.

This module provides queue management capabilities for
asynchronous job processing.
"""

import logging
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import heapq

from .job_models import EnrichmentJob, JobStatus, JobPriority, JobRetryPolicy

logger = logging.getLogger(__name__)


class JobQueue:
    """
    Priority-based job queue implementation.
    
    Manages background jobs with priority-based scheduling
    and retry capabilities.
    """
    
    def __init__(self):
        """Initialize the job queue."""
        self._queue: List[tuple] = []  # Priority queue
        self._jobs: Dict[str, EnrichmentJob] = {}  # Job storage
        self._lock = asyncio.Lock()
        logger.info("Initialized JobQueue")
    
    async def enqueue(
        self,
        job: EnrichmentJob,
        delay_seconds: int = 0,
        retry_policy: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Add a job to the queue.
        
        @param job: Job to enqueue
        @type job: EnrichmentJob
        @param delay_seconds: Delay before job becomes available
        @type delay_seconds: int
        @param retry_policy: Retry policy for the job
        @type retry_policy: Optional[Dict[str, Any]]
        @return: Job ID
        @rtype: str
        """
        async with self._lock:
            # Store job
            self._jobs[job.id] = job
            
            # Calculate when job should run
            run_at = datetime.now() + timedelta(seconds=delay_seconds)
            
            # Add to priority queue (priority, run_at, job_id)
            heapq.heappush(
                self._queue,
                (job.priority, run_at.timestamp(), job.id)
            )
            
            logger.info(
                f"Enqueued job {job.id} with priority {job.priority}, "
                f"delay {delay_seconds}s"
            )
            
            return job.id
    
    async def dequeue(self) -> Optional[EnrichmentJob]:
        """
        Get the next job from the queue.
        
        Returns the highest priority job that is ready to run.
        
        @return: Next job or None if queue is empty
        @rtype: Optional[EnrichmentJob]
        """
        async with self._lock:
            now = datetime.now().timestamp()
            
            while self._queue:
                # Peek at highest priority job
                priority, run_at, job_id = self._queue[0]
                
                # Check if job is ready to run
                if run_at <= now:
                    # Remove from queue
                    heapq.heappop(self._queue)
                    
                    # Get job
                    job = self._jobs.get(job_id)
                    if job and job.status == JobStatus.PENDING:
                        job.start()
                        logger.info(f"Dequeued job {job_id}")
                        return job
                else:
                    # No jobs ready to run
                    break
            
            return None
    
    async def complete_job(
        self,
        job_id: str,
        result: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Mark a job as completed.
        
        @param job_id: Job ID
        @type job_id: str
        @param result: Job result
        @type result: Optional[Dict[str, Any]]
        """
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].complete(result)
                logger.info(f"Completed job {job_id}")
    
    async def fail_job(
        self,
        job_id: str,
        error: str,
        retry: bool = True
    ) -> None:
        """
        Mark a job as failed.
        
        @param job_id: Job ID
        @type job_id: str
        @param error: Error message
        @type error: str
        @param retry: Whether to retry the job
        @type retry: bool
        """
        async with self._lock:
            if job_id in self._jobs:
                job = self._jobs[job_id]
                
                if retry and job.retry_count < 3:
                    # Retry with exponential backoff
                    job.retry()
                    delay = 2 ** job.retry_count * 10  # 10s, 20s, 40s
                    
                    # Re-enqueue for retry
                    run_at = datetime.now() + timedelta(seconds=delay)
                    heapq.heappush(
                        self._queue,
                        (job.priority, run_at.timestamp(), job.id)
                    )
                    
                    logger.info(
                        f"Retrying job {job_id} (attempt {job.retry_count}) "
                        f"in {delay}s"
                    )
                else:
                    # Mark as failed
                    job.fail(error)
                    logger.error(f"Failed job {job_id}: {error}")
    
    def get_job(self, job_id: str) -> Optional[EnrichmentJob]:
        """
        Get a job by ID.
        
        @param job_id: Job ID
        @type job_id: str
        @return: Job or None
        @rtype: Optional[EnrichmentJob]
        """
        return self._jobs.get(job_id)
    
    def get_stats(self) -> Dict[str, int]:
        """
        Get queue statistics.
        
        @return: Queue statistics
        @rtype: Dict[str, int]
        """
        stats = {
            "total": len(self._jobs),
            "pending": 0,
            "running": 0,
            "completed": 0,
            "failed": 0
        }
        
        for job in self._jobs.values():
            if job.status == JobStatus.PENDING:
                stats["pending"] += 1
            elif job.status == JobStatus.RUNNING:
                stats["running"] += 1
            elif job.status == JobStatus.COMPLETED:
                stats["completed"] += 1
            elif job.status == JobStatus.FAILED:
                stats["failed"] += 1
        
        return stats


class QueueManager:
    """
    Manager for job queue operations.
    
    Provides high-level interface for job queue management
    and background processing.
    """
    
    def __init__(self, queue: Optional[JobQueue] = None):
        """
        Initialize queue manager.
        
        @param queue: Job queue instance
        @type queue: Optional[JobQueue]
        """
        self.queue = queue or JobQueue()
        self._workers: List[asyncio.Task] = []
        self._running = False
        logger.info("Initialized QueueManager")
    
    async def start_workers(self, num_workers: int = 3) -> None:
        """
        Start background worker tasks.
        
        @param num_workers: Number of worker tasks
        @type num_workers: int
        """
        if self._running:
            logger.warning("Workers already running")
            return
        
        self._running = True
        
        for i in range(num_workers):
            worker = asyncio.create_task(self._worker_loop(i))
            self._workers.append(worker)
        
        logger.info(f"Started {num_workers} worker tasks")
    
    async def stop_workers(self) -> None:
        """Stop all worker tasks."""
        self._running = False
        
        # Cancel all workers
        for worker in self._workers:
            worker.cancel()
        
        # Wait for cancellation
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()
        
        logger.info("Stopped all worker tasks")
    
    async def _worker_loop(self, worker_id: int) -> None:
        """
        Worker loop for processing jobs.
        
        @param worker_id: Worker identifier
        @type worker_id: int
        """
        logger.info(f"Worker {worker_id} started")
        
        while self._running:
            try:
                # Get next job
                job = await self.queue.dequeue()
                
                if job:
                    logger.info(f"Worker {worker_id} processing job {job.id}")
                    
                    # Process job (placeholder - actual enrichment would go here)
                    await self._process_job(job)
                else:
                    # No jobs available, wait
                    await asyncio.sleep(1)
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}")
                await asyncio.sleep(1)
        
        logger.info(f"Worker {worker_id} stopped")
    
    async def _process_job(self, job: EnrichmentJob) -> None:
        """
        Process an enrichment job.
        
        @param job: Job to process
        @type job: EnrichmentJob
        """
        try:
            # Placeholder for actual enrichment logic
            # In production, this would:
            # 1. Fetch the context document
            # 2. Enrich with Tavily/other sources
            # 3. Update the document
            # 4. Store enriched data
            
            logger.info(f"Processing enrichment for context {job.context_id}")
            
            # Simulate processing
            await asyncio.sleep(2)
            
            # Mark as completed
            result = {
                "enriched_fields": ["venue_details", "artist_info"],
                "sources": ["tavily", "musicbrainz"],
                "timestamp": datetime.now().isoformat()
            }
            
            await self.queue.complete_job(job.id, result)
            
        except Exception as e:
            logger.error(f"Job {job.id} processing failed: {e}")
            await self.queue.fail_job(job.id, str(e))
    
    def calculate_priority(self, metadata: Dict[str, Any]) -> JobPriority:
        """
        Calculate job priority based on metadata.
        
        @param metadata: Job metadata
        @type metadata: Dict[str, Any]
        @return: Calculated priority
        @rtype: JobPriority
        """
        priority = JobPriority.MEDIUM
        
        # Higher priority for authenticated users
        if metadata.get("user_id"):
            priority = JobPriority.HIGH
        
        # Higher priority for new venues
        if metadata.get("has_venue") and not metadata.get("venue_cached"):
            priority = min(priority, JobPriority.HIGH)
        
        # Lower priority for duplicates
        if metadata.get("is_duplicate"):
            priority = JobPriority.LOW
        
        return priority
