"""
Main enrichment worker for background processing.

This module implements the main worker loop that pulls jobs from the queue
and processes enrichment tasks with rate limiting and error handling.

Key Features:
- Pull-based worker model
- Cloud Tasks integration (or in-memory for dev)
- Graceful shutdown
- Health checks
- Metrics tracking

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import signal
import sys
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

import structlog

# Optional Google Cloud Tasks import
try:
    from google.cloud import tasks_v2
    from google.api_core import exceptions as gcp_exceptions
    HAS_CLOUD_TASKS = True
except ImportError:
    HAS_CLOUD_TASKS = False
    tasks_v2 = None
    gcp_exceptions = None

from ...core.config.settings import Settings
from ..job_models import EnrichmentJob, JobStatus, JobPriority
from ..queue_manager import JobQueue
from .progressive_enhancer import ProgressiveEnhancer
from ..management.cost_manager import CostManager
from ..management.rate_limiter import RateLimiter, RateLimitException

logger = structlog.get_logger(__name__)


class EnrichmentWorker:
    """
    Background worker for processing enrichment jobs.
    
    This worker pulls jobs from a queue and processes them using
    the progressive enhancement pipeline with rate limiting and
    cost management.
    """
    
    def __init__(
        self,
        settings: Optional[Settings] = None,
        use_cloud_tasks: bool = False
    ):
        """
        Initialize enrichment worker.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        @param use_cloud_tasks: Whether to use Cloud Tasks or in-memory queue
        @type use_cloud_tasks: bool
        """
        self.settings = settings or Settings()
        self.use_cloud_tasks = use_cloud_tasks
        
        # Worker state
        self.running = False
        self.worker_id = f"worker-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        
        # Initialize services
        self.progressive_enhancer = ProgressiveEnhancer(settings)
        self.cost_manager = CostManager()
        self.rate_limiter = RateLimiter()
        
        # Queue setup
        if use_cloud_tasks and self.settings.google_cloud_project and HAS_CLOUD_TASKS:
            self.task_client = tasks_v2.CloudTasksAsyncClient()
            self.queue_path = self.task_client.queue_path(
                self.settings.google_cloud_project,
                "us-central1",  # Default location
                "enrichment-queue"
            )
        else:
            # Use in-memory queue for development
            self.task_client = None
            self.job_queue = JobQueue()
        
        # Metrics
        self.jobs_processed = 0
        self.jobs_failed = 0
        self.total_cost = 0.0
        self.start_time = None
        
        self.logger = logger.bind(
            service="enrichment_worker",
            worker_id=self.worker_id
        )
        
        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """
        Handle shutdown signals gracefully.
        
        @param signum: Signal number
        @param frame: Current stack frame
        """
        self.logger.info(f"Received signal {signum}, shutting down gracefully")
        self.running = False
    
    async def start(self):
        """
        Main worker loop - pulls and processes jobs.
        
        This method runs continuously until stopped, pulling jobs
        from the queue and processing them with appropriate error
        handling and rate limiting.
        """
        self.logger.info(
            "Starting enrichment worker",
            use_cloud_tasks=self.use_cloud_tasks
        )
        
        self.running = True
        self.start_time = datetime.now()
        
        while self.running:
            try:
                # Check if we can proceed with costs
                if not await self.cost_manager.can_proceed("enrichment"):
                    self.logger.warning("Cost budget exceeded, pausing worker")
                    await asyncio.sleep(300)  # Wait 5 minutes
                    continue
                
                # Pull next job from queue
                job = await self._pull_job()
                
                if not job:
                    # No jobs available, wait
                    await asyncio.sleep(5)
                    continue
                
                # Process the job
                await self.process_job(job)
                
                # Brief delay between jobs
                await asyncio.sleep(1)
                
            except asyncio.CancelledError:
                self.logger.info("Worker cancelled")
                break
                
            except Exception as e:
                self.logger.error(
                    f"Worker error: {e}",
                    error_type=type(e).__name__
                )
                await asyncio.sleep(10)  # Error backoff
        
        # Cleanup
        await self.shutdown()
    
    async def _pull_job(self) -> Optional[EnrichmentJob]:
        """
        Pull next job from queue.
        
        @return: Next job to process or None
        @rtype: Optional[EnrichmentJob]
        """
        if self.use_cloud_tasks and self.task_client:
            # Pull from Cloud Tasks
            try:
                # Cloud Tasks pull/lease not directly available in Python
                # Would need to implement using pull queue or Pub/Sub
                # For now, return None
                return None
                
            except Exception as e:
                self.logger.error(
                    "Failed to pull from Cloud Tasks",
                    error=str(e)
                )
                return None
        else:
            # Pull from in-memory queue
            return await self.job_queue.dequeue()
    
    async def process_job(self, job: EnrichmentJob):
        """
        Execute enrichment for a job.
        
        @param job: Enrichment job to process
        @type job: EnrichmentJob
        """
        self.logger.info(
            "Processing enrichment job",
            job_id=job.id,
            context_id=job.context_id,
            priority=job.priority
        )
        
        job.start()
        
        try:
            # Check rate limits for each service
            if not await self.rate_limiter.acquire("openrouter"):
                # Rate limited - requeue with delay
                await self._requeue_job(job, delay_seconds=60)
                return
            
            if not await self.rate_limiter.acquire("tavily"):
                # Rate limited - requeue with delay
                await self._requeue_job(job, delay_seconds=30)
                return
            
            # Execute enrichment
            result = await self.progressive_enhancer.enhance_context(
                context_id=job.context_id
            )
            
            # Record metrics
            await self._record_metrics(job, result)
            
            if result.success:
                job.complete({
                    "entities_enriched": result.entities_enriched,
                    "round": result.round,
                    "information_gain": result.information_gain
                })
                
                self.jobs_processed += 1
                
                self.logger.info(
                    "Job completed successfully",
                    job_id=job.id,
                    entities_enriched=result.entities_enriched
                )
                
                # Mark job as complete in queue
                if self.job_queue:
                    await self.job_queue.complete_job(job.id, job.result)
                    
            elif result.skipped:
                # Job was skipped for valid reason
                job.complete({
                    "skipped": True,
                    "reason": result.reason
                })
                
                self.logger.info(
                    "Job skipped",
                    job_id=job.id,
                    reason=result.reason
                )
                
                if self.job_queue:
                    await self.job_queue.complete_job(job.id, job.result)
                    
            else:
                # Job failed
                raise Exception(f"Enrichment failed: {result.reason}")
                
        except RateLimitException as e:
            # Service hit rate limit - requeue with exponential backoff
            delay = min(300, 60 * (2 ** job.retry_count))
            await self._requeue_job(job, delay_seconds=delay)
            
            self.logger.warning(
                f"Rate limited, requeueing job {job.id} with {delay}s delay"
            )
            
        except Exception as e:
            self.jobs_failed += 1
            error_msg = str(e)
            
            self.logger.error(
                "Job processing failed",
                job_id=job.id,
                error=error_msg,
                retry_count=job.retry_count
            )
            
            # Check if should retry
            if job.retry_count < 3:
                job.retry()
                await self._requeue_job(job, delay_seconds=60 * (2 ** job.retry_count))
            else:
                job.fail(error_msg)
                
                if self.job_queue:
                    await self.job_queue.fail_job(job.id, error_msg, retry=False)
    
    async def _requeue_job(self, job: EnrichmentJob, delay_seconds: int):
        """
        Requeue a job with delay.
        
        @param job: Job to requeue
        @type job: EnrichmentJob
        @param delay_seconds: Delay before processing
        @type delay_seconds: int
        """
        job.retry()
        
        if self.job_queue:
            # Re-enqueue with delay
            await self.job_queue.enqueue(job, delay_seconds=delay_seconds)
        
        self.logger.info(
            f"Job requeued with {delay_seconds}s delay",
            job_id=job.id,
            retry_count=job.retry_count
        )
    
    async def _record_metrics(self, job: EnrichmentJob, result: Any):
        """
        Record metrics for monitoring.
        
        @param job: Processed job
        @type job: EnrichmentJob
        @param result: Processing result
        @type result: Any
        """
        # Estimate costs
        estimated_cost = 0.001  # Base cost
        if result.entities_enriched > 0:
            # Tavily searches
            estimated_cost += result.entities_enriched * 0.001
            # LLM synthesis
            estimated_cost += result.entities_enriched * 0.0005
        
        self.total_cost += estimated_cost
        
        # Record in cost manager
        await self.cost_manager.record_cost("enrichment", estimated_cost)
        
        # Log metrics
        if self.jobs_processed % 10 == 0:
            runtime = (datetime.now() - self.start_time).total_seconds()
            self.logger.info(
                "Worker metrics",
                jobs_processed=self.jobs_processed,
                jobs_failed=self.jobs_failed,
                total_cost=f"${self.total_cost:.4f}",
                runtime_seconds=runtime,
                jobs_per_minute=self.jobs_processed / (runtime / 60) if runtime > 0 else 0
            )
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Get worker health status.
        
        @return: Health status dictionary
        @rtype: Dict[str, Any]
        """
        runtime = 0
        if self.start_time:
            runtime = (datetime.now() - self.start_time).total_seconds()
        
        return {
            "worker_id": self.worker_id,
            "running": self.running,
            "jobs_processed": self.jobs_processed,
            "jobs_failed": self.jobs_failed,
            "total_cost": self.total_cost,
            "runtime_seconds": runtime,
            "uptime": str(timedelta(seconds=int(runtime)))
        }
    
    async def shutdown(self):
        """
        Gracefully shutdown the worker.
        """
        self.logger.info(
            "Shutting down worker",
            jobs_processed=self.jobs_processed,
            jobs_failed=self.jobs_failed,
            total_cost=f"${self.total_cost:.4f}"
        )
        
        self.running = False
        
        # Cleanup resources
        if self.task_client:
            await self.task_client.close()


async def run_worker(settings: Optional[Settings] = None):
    """
    Run a single enrichment worker.
    
    @param settings: Application settings
    @type settings: Optional[Settings]
    """
    worker = EnrichmentWorker(settings=settings, use_cloud_tasks=False)
    
    try:
        await worker.start()
    except KeyboardInterrupt:
        logger.info("Worker interrupted by user")
    except Exception as e:
        logger.error(f"Worker failed: {e}")
    finally:
        await worker.shutdown()


if __name__ == "__main__":
    # Run worker directly
    asyncio.run(run_worker())
