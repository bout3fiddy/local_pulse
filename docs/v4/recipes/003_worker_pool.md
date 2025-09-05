# Recipe: Worker Pool Implementation

## Overview

Build a scalable worker pool system that processes jobs from the queue asynchronously. Workers handle extraction, enrichment, and notification tasks with automatic scaling and error recovery.

## Location

Create files:

- `de_onderbuik_v4/core/queue/workers.py` (worker pool manager)
- `de_onderbuik_v4/workers/extraction_worker.py` (extraction processing)
- `de_onderbuik_v4/workers/enrichment_worker.py` (enrichment processing)
- `de_onderbuik_v4/workers/notification_worker.py` (notifications)
- `de_onderbuik_v4/workers/base_worker.py` (base worker class)

## Contract to Implement

Reference: `de_onderbuik_v4/core/contracts/queue.py` (Worker interface)

## Architecture Context

The Worker Pool provides:

- Concurrent job processing with configurable parallelism
- Specialized workers for different job types
- Automatic scaling based on queue depth
- Graceful shutdown and job handoff
- Error handling with retry logic

## Implementation Instructions

### Step 1: Base Worker Class

Create `de_onderbuik_v4/workers/base_worker.py`:

```python
"""
Base Worker - Abstract Worker Implementation

Purpose:
    Provides common functionality for all worker types.
    Handles job lifecycle, error recovery, and metrics.

Critical Components:
    - BaseWorker: Abstract base class for workers
    - WorkerContext: Shared context for worker execution
    - WorkerMetrics: Performance tracking

Navigation Guide:
    1. BaseWorker abstract class definition (lines 30-150)
    2. Job processing lifecycle (lines 151-250)
    3. Error handling and retry logic (lines 251-350)
    4. Metrics and monitoring (lines 351-400)

Design Decisions:
    - Abstract base enforces consistent worker behavior
    - Automatic retry with exponential backoff
    - Graceful shutdown preserves in-flight jobs
    - Trade-off: Consistency over performance - all workers follow same pattern

Dependencies:
    - Used by: All specific worker implementations
    - Depends on: queue_service.py, job_models.py
    - External: None

Example Usage:
    class MyWorker(BaseWorker):
        async def process(self, job: Job) -> Dict:
            # Worker-specific logic
            return result

Performance Notes:
    - Job claim: 10ms
    - Status updates: 5ms
    - Heartbeat interval: 30s
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, TypeVar
from datetime import datetime, timedelta
import asyncio
import signal
import sys

from core.queue.job_models import Job, JobStatus, JobType
from core.queue.queue_service import QueueService
from core.observability.structured_logger import get_logger
from core.observability.metrics_implementation import MetricsCollector

# ============================================================================
# WORKER CONTEXT
# ============================================================================

class WorkerContext:
    """Shared context for worker execution."""

    def __init__(self,
                 worker_id: str,
                 queue_service: QueueService,
                 chromadb_client: Any):
        """
        Initialize worker context.

        @param worker_id: Unique worker identifier
        @param queue_service: Queue service instance
        @param chromadb_client: Database client
        """
        self.worker_id = worker_id
        self.queue_service = queue_service
        self.chromadb = chromadb_client
        self.logger = get_logger(f"worker.{worker_id}")
        self.metrics = MetricsCollector()
        self.shutdown_requested = False
        self.current_job: Optional[Job] = None

# ============================================================================
# BASE WORKER CLASS
# ============================================================================

JobT = TypeVar('JobT', bound=Job)

class BaseWorker(ABC):
    """Abstract base class for all workers."""

    def __init__(self,
                 context: WorkerContext,
                 job_type: JobType,
                 max_concurrent: int = 1):
        """
        Initialize base worker.

        @param context: Worker execution context
        @param job_type: Type of jobs this worker processes
        @param max_concurrent: Max concurrent jobs
        """
        self.context = context
        self.job_type = job_type
        self.max_concurrent = max_concurrent
        self.active_jobs: Dict[str, Job] = {}
        self._setup_signal_handlers()

    def _setup_signal_handlers(self):
        """Setup graceful shutdown handlers."""
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

    def _handle_shutdown(self, signum, frame):
        """Handle shutdown signal gracefully."""
        self.context.logger.info(
            "Shutdown requested",
            extra={"signal": signum, "active_jobs": len(self.active_jobs)}
        )
        self.context.shutdown_requested = True

    async def run(self):
        """
        Main worker loop.

        Continuously processes jobs until shutdown.
        """
        self.context.logger.info(
            f"Worker started",
            extra={
                "worker_id": self.context.worker_id,
                "job_type": self.job_type.value,
                "max_concurrent": self.max_concurrent
            }
        )

        # Create concurrent job processors
        tasks = [
            self._process_loop()
            for _ in range(self.max_concurrent)
        ]

        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            self.context.logger.error(f"Worker error: {e}")
        finally:
            await self._cleanup()

    async def _process_loop(self):
        """Process jobs in a loop."""
        while not self.context.shutdown_requested:
            try:
                # Get job from queue
                jobs = await self.context.queue_service.queue_manager.dequeue(
                    job_type=self.job_type,
                    count=1
                )

                if not jobs:
                    # No jobs available, wait
                    await asyncio.sleep(1)
                    continue

                job = jobs[0]
                await self._process_job(job)

            except Exception as e:
                self.context.logger.error(
                    f"Process loop error: {e}",
                    exc_info=True
                )
                await asyncio.sleep(5)  # Back off on error

    async def _process_job(self, job: Job):
        """
        Process a single job with error handling.

        @param job: Job to process
        """
        job_start = datetime.now()

        try:
            # Track active job
            self.active_jobs[job.id] = job
            self.context.current_job = job

            self.context.logger.info(
                "Processing job",
                extra={
                    "job_id": job.id,
                    "job_type": job.type.value,
                    "retry_count": job.retry_count
                }
            )

            # Call worker-specific processing
            result = await self.process(job)

            # Update job status
            await self._complete_job(job, result)

            # Record metrics
            duration = (datetime.now() - job_start).total_seconds()
            self.context.metrics.observe(
                "worker_job_duration",
                duration,
                labels={
                    "worker_id": self.context.worker_id,
                    "job_type": job.type.value,
                    "status": "success"
                }
            )

        except Exception as e:
            await self._handle_job_error(job, e)

        finally:
            # Clean up
            self.active_jobs.pop(job.id, None)
            self.context.current_job = None

    @abstractmethod
    async def process(self, job: JobT) -> Dict[str, Any]:
        """
        Process job - must be implemented by subclass.

        @param job: Job to process
        @return: Processing result
        """
        pass

    async def _complete_job(self, job: Job, result: Dict[str, Any]):
        """
        Mark job as completed.

        @param job: Completed job
        @param result: Processing result
        """
        # Update job in queue
        self.context.queue_service.queue_manager.job_queue.update(
            ids=[job.id],
            metadatas=[{
                "status": JobStatus.COMPLETED.value,
                "completed_at": datetime.now().isoformat(),
                "result": result
            }]
        )

        self.context.logger.info(
            "Job completed",
            extra={
                "job_id": job.id,
                "duration_ms": int((datetime.now() - job.created_at).total_seconds() * 1000)
            }
        )

    async def _handle_job_error(self, job: Job, error: Exception):
        """
        Handle job processing error.

        @param job: Failed job
        @param error: Exception that occurred
        """
        self.context.logger.error(
            f"Job failed: {error}",
            extra={
                "job_id": job.id,
                "retry_count": job.retry_count,
                "error_type": type(error).__name__
            }
        )

        # Check retry limit
        if job.retry_count >= job.max_retries:
            # Move to DLQ
            await self.context.queue_service.queue_manager.move_to_dlq(
                job,
                f"Max retries exceeded: {error}"
            )
        else:
            # Requeue with backoff
            job.retry_count += 1
            backoff = 2 ** job.retry_count  # Exponential backoff

            self.context.queue_service.queue_manager.job_queue.update(
                ids=[job.id],
                metadatas=[{
                    "status": JobStatus.PENDING.value,
                    "retry_count": job.retry_count,
                    "visible_after": (
                        datetime.now() + timedelta(seconds=backoff)
                    ).isoformat(),
                    "last_error": str(error)
                }]
            )

    async def _cleanup(self):
        """Clean up on shutdown."""
        self.context.logger.info(
            "Worker shutting down",
            extra={"active_jobs": list(self.active_jobs.keys())}
        )

        # Wait for active jobs to complete
        timeout = 30  # seconds
        start = datetime.now()

        while self.active_jobs and (datetime.now() - start).seconds < timeout:
            await asyncio.sleep(1)

        if self.active_jobs:
            # Force release remaining jobs
            for job_id in self.active_jobs:
                self.context.logger.warning(
                    f"Force releasing job {job_id}"
                )
                # Reset to pending for another worker
                self.context.queue_service.queue_manager.job_queue.update(
                    ids=[job_id],
                    metadatas=[{"status": JobStatus.PENDING.value}]
                )
```

### Step 2: Extraction Worker

Create `de_onderbuik_v4/workers/extraction_worker.py`:

```python
"""
Extraction Worker - Process Extraction Jobs

Purpose:
    Processes poster/text extraction jobs from queue.
    Uses UnifiedExtractor for consistent extraction.

Critical Components:
    - ExtractionWorker: Processes extraction jobs
    - ResultSaver: Stores extraction results in ChromaDB

Navigation Guide:
    1. Worker initialization (lines 30-50)
    2. Main processing logic (lines 51-150)
    3. Result storage (lines 151-200)
    4. Session notification (lines 201-250)

Design Decisions:
    - Uses UnifiedExtractor for all extraction
    - Saves to ChromaDB events collection
    - Notifies active sessions immediately
    - Trade-off: Completeness over speed - full extraction for organizers

Dependencies:
    - Used by: Worker pool manager
    - Depends on: UnifiedExtractor, ChromaDB
    - External: OpenRouter API (via UnifiedExtractor), OpenAI (embeddings only)

Example Usage:
    worker = ExtractionWorker(context)
    await worker.run()

Performance Notes:
    - Average processing: 2-5 seconds
    - ChromaDB write: 50ms
    - Notification: 10ms
"""

from typing import Dict, Any
import base64

from workers.base_worker import BaseWorker, WorkerContext
from core.queue.job_models import ExtractionJob, JobType, NotificationJob
from core.extraction.unified import UnifiedExtractor
from core.observability.structured_logger import get_logger
# Optional: Only import if using OpenAI embeddings for higher quality
# from chromadb.utils import embedding_functions
# from core.contracts.config import SystemConfig

class ExtractionWorker(BaseWorker):
    """Worker for processing extraction jobs."""

    def __init__(self, context: WorkerContext):
        """
        Initialize extraction worker.

        @param context: Worker execution context
        """
        super().__init__(context, JobType.EXTRACTION, max_concurrent=2)
        self.extractor = UnifiedExtractor()
        self.logger = get_logger(__name__)

        # OPTION 1: Use ChromaDB's FREE default embeddings (all-MiniLM-L6-v2)
        # No API keys needed, good quality for most use cases
        self.events_collection = context.chromadb.get_or_create_collection(
            name="events"
            # ChromaDB uses default embedding function automatically!
        )

        # OPTION 2: Use OpenAI embeddings only if you need higher quality
        # Uncomment below to use OpenAI (costs money):
        # config = SystemConfig()
        # from chromadb.utils import embedding_functions
        # openai_ef = embedding_functions.OpenAIEmbeddingFunction(
        #     api_key=config.models.openai_api_key,
        #     model_name=config.models.embedding_model  # text-embedding-3-small
        # )
        # self.events_collection = context.chromadb.get_or_create_collection(
        #     name="events",
        #     embedding_function=openai_ef
        # )

    async def process(self, job: ExtractionJob) -> Dict[str, Any]:
        """
        Process extraction job.

        @param job: Extraction job to process
        @return: Extraction result with event ID
        """
        try:
            self.logger.info(
                "Starting extraction",
                extra={
                    "job_id": job.id,
                    "content_type": job.content_type,
                    "mode": job.extraction_mode
                }
            )

            # Handle image content
            content = job.content
            if job.content_type == "image":
                # Assume base64 encoded
                content = await self._process_image(content)

            # Extract using UnifiedExtractor
            extracted = await self.extractor.extract(
                content=content,
                mode=job.extraction_mode,
                image_url=job.source_url
            )

            # Save to ChromaDB - it handles embeddings automatically!
            event_id = f"evt_{job.id[:8]}"

            # ChromaDB will automatically generate embeddings from documents
            self.events_collection.add(
                ids=[event_id],
                documents=[extracted.narrative or extracted.to_searchable_text()],
                # No manual embeddings needed - ChromaDB does it!
                metadatas={
                    "title": extracted.title,
                    "date": extracted.date.isoformat() if extracted.date else None,
                    "venue": extracted.venue,
                    "venue_address": extracted.venue_address,
                    "artists": ",".join(extracted.artists) if extracted.artists else None,
                    "price_min": extracted.price_min,
                    "price_max": extracted.price_max,
                    "event_type": extracted.event_type,
                    "extraction_confidence": extracted.confidence,
                    "organizer_id": job.organizer_id,
                    "source_url": job.source_url,
                    "extracted_at": datetime.now().isoformat()
                }
            )

            self.logger.info(
                "Extraction completed",
                extra={
                    "job_id": job.id,
                    "event_id": event_id,
                    "confidence": extracted.confidence
                }
            )

            # Notify session if active
            if job.session_id:
                await self._notify_session(
                    job.session_id,
                    event_id,
                    extracted
                )

            # Queue enrichment job
            if extracted.confidence > 0.7:  # High confidence
                await self.context.queue_service.submit_enrichment(
                    event_id=event_id,
                    targets=["venue", "artist"]
                )

            return {
                "event_id": event_id,
                "extracted": extracted.dict(),
                "confidence": extracted.confidence
            }

        except Exception as e:
            self.logger.error(
                f"Extraction failed: {e}",
                extra={"job_id": job.id}
            )
            raise

    async def _process_image(self, base64_content: str) -> str:
        """
        Process image content using OpenRouter vision model.

        @param base64_content: Base64 encoded image
        @return: Extracted text from poster
        """
        # Use OpenRouter with Gemini vision model for poster analysis
        import aiohttp
        from core.contracts.config import SystemConfig

        config = SystemConfig()

        headers = {
            "Authorization": f"Bearer {config.models.openrouter_api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": config.models.vision_model,  # google/gemini-2.0-flash-exp
            "messages": [{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Extract all event information from this poster. Include: event name, venue, date, time, price, performers, and any other relevant details."
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_content}"
                        }
                    }
                ]
            }],
            "max_tokens": 1000,
            "temperature": 0.3  # Lower temperature for more consistent extraction
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    return result["choices"][0]["message"]["content"]
                else:
                    # Fall back to simpler model if primary fails
                    payload["model"] = config.models.fallback_vision_model
                    async with session.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers=headers,
                        json=payload
                    ) as fallback_response:
                        if fallback_response.status == 200:
                            result = await fallback_response.json()
                            return result["choices"][0]["message"]["content"]
                        else:
                            raise Exception(f"Vision model failed: {fallback_response.status}")

    async def _notify_session(self,
                            session_id: str,
                            event_id: str,
                            extracted: Any):
        """
        Notify active session of extraction result.

        @param session_id: Session to notify
        @param event_id: Created event ID
        @param extracted: Extraction result
        """
        notification = NotificationJob(
            notification_type="websocket",
            recipient=session_id,
            subject="Extraction Complete",
            message=f"Successfully extracted: {extracted.title}",
            metadata={
                "event_id": event_id,
                "title": extracted.title,
                "venue": extracted.venue,
                "date": extracted.date.isoformat() if extracted.date else None
            }
        )

        await self.context.queue_service.queue_manager.enqueue(notification)
```

### Step 3: Worker Pool Manager

Create `de_onderbuik_v4/core/queue/workers.py`:

```python
"""
Worker Pool Manager - Orchestrates Worker Pool

Purpose:
    Manages a pool of workers with auto-scaling and monitoring.
    Handles worker lifecycle and health checks.

Critical Components:
    - WorkerPool: Main pool manager
    - WorkerScaler: Auto-scaling logic
    - PoolMonitor: Health and performance monitoring

Navigation Guide:
    1. Pool initialization and configuration (lines 30-80)
    2. Worker spawning and management (lines 81-180)
    3. Auto-scaling logic (lines 181-280)
    4. Health monitoring (lines 281-350)

Design Decisions:
    - Dynamic scaling based on queue depth
    - Graceful worker shutdown on scale-down
    - Health checks every 30 seconds
    - Trade-off: Resource usage vs responsiveness - prefer slight over-provisioning

Dependencies:
    - Used by: Main application startup
    - Depends on: All worker implementations, queue service
    - External: System resources (CPU/memory monitoring)

Example Usage:
    pool = WorkerPool(chromadb_client)
    await pool.start()
    # Pool runs until shutdown
    await pool.stop()

Performance Notes:
    - Scaling decision: every 30s
    - Worker spawn time: 100-500ms
    - Health check overhead: <1% CPU
"""

from typing import Dict, List, Optional
import asyncio
from datetime import datetime
import psutil

from core.queue.queue_service import QueueService
from workers.base_worker import WorkerContext
from workers.extraction_worker import ExtractionWorker
from workers.enrichment_worker import EnrichmentWorker
from workers.notification_worker import NotificationWorker
from core.observability.structured_logger import get_logger
from core.observability.metrics_implementation import MetricsCollector

# ============================================================================
# WORKER POOL CONFIGURATION
# ============================================================================

POOL_CONFIG = {
    "extraction": {
        "min_workers": 1,
        "max_workers": 5,
        "scale_threshold": 10,  # Queue depth to trigger scale
        "worker_class": ExtractionWorker
    },
    "enrichment": {
        "min_workers": 1,
        "max_workers": 3,
        "scale_threshold": 20,
        "worker_class": EnrichmentWorker
    },
    "notification": {
        "min_workers": 1,
        "max_workers": 2,
        "scale_threshold": 50,
        "worker_class": NotificationWorker
    }
}

# ============================================================================
# WORKER POOL MANAGER
# ============================================================================

class WorkerPool:
    """Manages pool of background workers."""

    def __init__(self, chromadb_client):
        """
        Initialize worker pool.

        @param chromadb_client: ChromaDB client instance
        """
        self.chromadb = chromadb_client
        self.queue_service = QueueService(chromadb_client)
        self.logger = get_logger(__name__)
        self.metrics = MetricsCollector()

        self.workers: Dict[str, List[asyncio.Task]] = {
            "extraction": [],
            "enrichment": [],
            "notification": []
        }

        self.running = False
        self.scaler = WorkerScaler(self)
        self.monitor = PoolMonitor(self)

    async def start(self):
        """
        Start worker pool with minimum workers.
        """
        self.logger.info("Starting worker pool")
        self.running = True

        # Start minimum workers for each type
        for worker_type, config in POOL_CONFIG.items():
            for i in range(config["min_workers"]):
                await self._spawn_worker(worker_type)

        # Start auto-scaler
        asyncio.create_task(self.scaler.run())

        # Start monitor
        asyncio.create_task(self.monitor.run())

        self.logger.info(
            "Worker pool started",
            extra={
                "workers": {k: len(v) for k, v in self.workers.items()}
            }
        )

    async def stop(self):
        """
        Gracefully stop all workers.
        """
        self.logger.info("Stopping worker pool")
        self.running = False

        # Cancel all worker tasks
        for worker_type, tasks in self.workers.items():
            for task in tasks:
                task.cancel()

        # Wait for workers to finish
        all_tasks = []
        for tasks in self.workers.values():
            all_tasks.extend(tasks)

        await asyncio.gather(*all_tasks, return_exceptions=True)

        self.logger.info("Worker pool stopped")

    async def _spawn_worker(self, worker_type: str) -> asyncio.Task:
        """
        Spawn a new worker.

        @param worker_type: Type of worker to spawn
        @return: Worker task
        """
        worker_id = f"{worker_type}_{len(self.workers[worker_type])}"

        context = WorkerContext(
            worker_id=worker_id,
            queue_service=self.queue_service,
            chromadb_client=self.chromadb
        )

        # Get worker class
        worker_class = POOL_CONFIG[worker_type]["worker_class"]
        worker = worker_class(context)

        # Create and track task
        task = asyncio.create_task(worker.run())
        self.workers[worker_type].append(task)

        self.logger.info(
            f"Spawned worker",
            extra={"worker_id": worker_id, "type": worker_type}
        )

        self.metrics.increment(
            "worker_pool_size",
            labels={"type": worker_type}
        )

        return task

    async def _terminate_worker(self, worker_type: str):
        """
        Terminate a worker (newest first).

        @param worker_type: Type of worker to terminate
        """
        if not self.workers[worker_type]:
            return

        task = self.workers[worker_type].pop()
        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass

        self.logger.info(
            f"Terminated worker",
            extra={"type": worker_type}
        )

        self.metrics.decrement(
            "worker_pool_size",
            labels={"type": worker_type}
        )

# ============================================================================
# AUTO-SCALER
# ============================================================================

class WorkerScaler:
    """Auto-scales workers based on queue depth."""

    def __init__(self, pool: WorkerPool):
        self.pool = pool
        self.logger = get_logger(__name__)

    async def run(self):
        """
        Scaling loop - runs every 30 seconds.
        """
        while self.pool.running:
            try:
                await self._scale_workers()
                await asyncio.sleep(30)

            except Exception as e:
                self.logger.error(f"Scaler error: {e}")
                await asyncio.sleep(30)

    async def _scale_workers(self):
        """
        Make scaling decisions based on queue depth.
        """
        stats = await self.pool.queue_service.get_queue_stats()

        for worker_type, config in POOL_CONFIG.items():
            current_workers = len(self.pool.workers[worker_type])
            queue_depth = stats.get(f"{worker_type}_pending", 0)

            # Scale up if needed
            if queue_depth > config["scale_threshold"] * current_workers:
                if current_workers < config["max_workers"]:
                    await self.pool._spawn_worker(worker_type)
                    self.logger.info(
                        f"Scaled up {worker_type}",
                        extra={
                            "queue_depth": queue_depth,
                            "workers": current_workers + 1
                        }
                    )

            # Scale down if idle
            elif queue_depth < config["scale_threshold"] * 0.3 * current_workers:
                if current_workers > config["min_workers"]:
                    await self.pool._terminate_worker(worker_type)
                    self.logger.info(
                        f"Scaled down {worker_type}",
                        extra={
                            "queue_depth": queue_depth,
                            "workers": current_workers - 1
                        }
                    )

# ============================================================================
# POOL MONITOR
# ============================================================================

class PoolMonitor:
    """Monitors worker pool health."""

    def __init__(self, pool: WorkerPool):
        self.pool = pool
        self.logger = get_logger(__name__)

    async def run(self):
        """
        Monitoring loop.
        """
        while self.pool.running:
            try:
                await self._check_health()
                await asyncio.sleep(30)

            except Exception as e:
                self.logger.error(f"Monitor error: {e}")
                await asyncio.sleep(30)

    async def _check_health(self):
        """
        Check worker health and system resources.
        """
        # Check system resources
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()

        if cpu_percent > 80:
            self.logger.warning(
                "High CPU usage",
                extra={"cpu_percent": cpu_percent}
            )

        if memory.percent > 80:
            self.logger.warning(
                "High memory usage",
                extra={"memory_percent": memory.percent}
            )

        # Check worker status
        dead_workers = []
        for worker_type, tasks in self.pool.workers.items():
            for task in tasks:
                if task.done():
                    dead_workers.append((worker_type, task))

        # Replace dead workers
        for worker_type, task in dead_workers:
            self.pool.workers[worker_type].remove(task)

            # Check if task failed with error
            try:
                task.result()
            except Exception as e:
                self.logger.error(
                    f"Worker died: {e}",
                    extra={"type": worker_type}
                )

            # Spawn replacement
            await self.pool._spawn_worker(worker_type)
```

### Step 4: Create Placeholder Workers

Create stub for `de_onderbuik_v4/workers/enrichment_worker.py`:

```python
"""
Enrichment Worker - Process Enrichment Jobs

Purpose:
    Enriches events with venue and artist data from external sources.

[Implementation details similar to ExtractionWorker]
"""

from workers.base_worker import BaseWorker, WorkerContext
from core.queue.job_models import EnrichmentJob, JobType

class EnrichmentWorker(BaseWorker):
    """Worker for processing enrichment jobs."""

    def __init__(self, context: WorkerContext):
        super().__init__(context, JobType.ENRICHMENT, max_concurrent=3)

    async def process(self, job: EnrichmentJob) -> Dict[str, Any]:
        # TODO: Implement enrichment logic
        # 1. Load event from ChromaDB
        # 2. Call enrichment services
        # 3. Update event with enriched data
        return {"status": "enriched", "event_id": job.event_id}
```

Create stub for `de_onderbuik_v4/workers/notification_worker.py`:

```python
"""
Notification Worker - Process Notification Jobs

Purpose:
    Sends notifications via websocket, email, or webhook.

[Implementation details similar to ExtractionWorker]
"""

from workers.base_worker import BaseWorker, WorkerContext
from core.queue.job_models import NotificationJob, JobType

class NotificationWorker(BaseWorker):
    """Worker for processing notification jobs."""

    def __init__(self, context: WorkerContext):
        super().__init__(context, JobType.NOTIFICATION, max_concurrent=5)

    async def process(self, job: NotificationJob) -> Dict[str, Any]:
        # TODO: Implement notification logic
        # 1. Route based on notification type
        # 2. Send notification
        # 3. Track delivery status
        return {"status": "sent", "recipient": job.recipient}
```

## Validation Checklist

- [ ] Base worker provides consistent interface
- [ ] Workers process jobs asynchronously
- [ ] Graceful shutdown preserves jobs
- [ ] Auto-scaling based on queue depth
- [ ] Dead workers are replaced automatically
- [ ] System resource monitoring
- [ ] Retry logic with exponential backoff
- [ ] Jobs moved to DLQ after max retries
- [ ] Comprehensive logging and metrics

## Expected Outcomes

1. **Scalable processing** - handles load spikes automatically
2. **Resilient execution** - retries and error recovery
3. **Observable system** - metrics and logging throughout
4. **Clean shutdown** - no job loss on restart
5. **Resource efficiency** - scales down when idle

## Common Pitfalls to Avoid

1. **Don't block in workers** - always use async
2. **Don't lose jobs on shutdown** - graceful cleanup
3. **Don't scale too aggressively** - causes thrashing
4. **Don't ignore dead workers** - replace them
5. **Don't process without monitoring** - track everything

## Integration Notes

Start worker pool on application startup:

```python
# In main application
async def startup():
    chromadb = get_chromadb_client()
    worker_pool = WorkerPool(chromadb)
    await worker_pool.start()

async def shutdown():
    await worker_pool.stop()
```

## Next Steps

After implementing Worker Pool:

1. Create ingestion endpoint (Recipe 004) to submit jobs
2. Test with real extraction workloads
3. Monitor scaling behavior
4. Tune thresholds and limits
5. Add worker-specific optimizations

---

_"Process in parallel, fail in isolation."_
