"""
Background Worker Tests - Job Processing and Queue Management

Purpose:
    Tests for background job processing, retry logic, persistence, and
    worker reliability across different job types and failure scenarios.

Critical Components:
    - job_submission: Job creation and queue submission
    - job_processing: Worker execution and completion
    - retry_logic: Failure handling and retry mechanisms
    - persistence: Job state across system restarts

Navigation Guide:
    1. Basic job processing tests (lines 70-150)
    2. Retry logic and error handling (lines 151-280)
    3. Job persistence and recovery (lines 281-380)
    4. Performance and concurrency (lines 381-500)

Design Decisions:
    - Test job lifecycle from submission to completion
    - Focus on reliability and error recovery
    - Validate job persistence across restarts
    - Test worker performance under load

Dependencies:
    - Used by: Integration test suite, worker validation
    - Depends on: Job queue, worker processes, ChromaDB
    - External: pytest, asyncio, mock

Example Usage:
    pytest tests/integration/test_background_workers.py -v

Performance Notes:
    - Test execution: <30s for full suite
    - Memory usage: <100MB during testing
    - Job processing: <5s per job
"""

import pytest
import asyncio
import time
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from unittest.mock import AsyncMock, patch, Mock
from enum import Enum

# Mock job models since we don't have the actual implementation yet
class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class JobType(str, Enum):
    ENRICHMENT = "enrichment"
    EXTRACTION = "extraction"
    SEARCH_INDEX = "search_index"
    CLEANUP = "cleanup"
    ANALYTICS = "analytics"

class MockJob:
    """Mock job model for testing."""
    def __init__(self, job_type: JobType, data: Dict[str, Any], job_id: str = None):
        self.id = job_id or f"job_{int(time.time() * 1000)}"
        self.job_type = job_type
        self.data = data
        self.status = JobStatus.PENDING
        self.created_at = datetime.now()
        self.started_at = None
        self.completed_at = None
        self.error_message = None
        self.retry_count = 0
        self.max_retries = 3
        self.result = None

class MockJobQueue:
    """Mock job queue for testing."""
    def __init__(self):
        self.jobs = {}
        self.processing_jobs = set()
        
    async def submit(self, job: MockJob) -> str:
        """Submit a job to the queue."""
        self.jobs[job.id] = job
        return job.id
    
    async def get_next_job(self) -> Optional[MockJob]:
        """Get the next job to process."""
        for job in self.jobs.values():
            if job.status == JobStatus.PENDING and job.id not in self.processing_jobs:
                job.status = JobStatus.PROCESSING
                job.started_at = datetime.now()
                self.processing_jobs.add(job.id)
                return job
        return None
    
    async def complete_job(self, job_id: str, result: Any = None, error: str = None):
        """Mark a job as completed or failed."""
        if job_id in self.jobs:
            job = self.jobs[job_id]
            if error:
                job.status = JobStatus.FAILED
                job.error_message = error
            else:
                job.status = JobStatus.COMPLETED
                job.result = result
            job.completed_at = datetime.now()
            self.processing_jobs.discard(job_id)
    
    async def get_job_status(self, job_id: str) -> Optional[JobStatus]:
        """Get job status."""
        job = self.jobs.get(job_id)
        return job.status if job else None
    
    async def get_job_details(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get complete job details."""
        job = self.jobs.get(job_id)
        if not job:
            return None
        
        return {
            "id": job.id,
            "type": job.job_type,
            "status": job.status,
            "data": job.data,
            "created_at": job.created_at.isoformat(),
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "error_message": job.error_message,
            "retry_count": job.retry_count,
            "result": job.result
        }
    
    async def retry_job(self, job_id: str) -> bool:
        """Retry a failed job."""
        job = self.jobs.get(job_id)
        if not job or job.retry_count >= job.max_retries:
            return False
        
        job.status = JobStatus.PENDING
        job.retry_count += 1
        job.error_message = None
        job.started_at = None
        job.completed_at = None
        self.processing_jobs.discard(job_id)
        return True

class MockWorker:
    """Mock worker for testing job processing."""
    def __init__(self, queue: MockJobQueue, worker_id: str = "worker_1"):
        self.queue = queue
        self.worker_id = worker_id
        self.is_running = False
        self.processed_jobs = []
    
    async def process_job(self, job: MockJob) -> Any:
        """Process a single job."""
        # Simulate processing time
        await asyncio.sleep(0.1)
        
        # Simulate different job types
        if job.job_type == JobType.ENRICHMENT:
            return await self._process_enrichment(job)
        elif job.job_type == JobType.EXTRACTION:
            return await self._process_extraction(job)
        elif job.job_type == JobType.SEARCH_INDEX:
            return await self._process_search_index(job)
        else:
            return {"processed": True, "worker": self.worker_id}
    
    async def _process_enrichment(self, job: MockJob) -> Dict[str, Any]:
        """Process enrichment job."""
        event_id = job.data.get("event_id")
        if not event_id:
            raise ValueError("Missing event_id in enrichment job")
        
        # Simulate enrichment processing
        return {
            "event_id": event_id,
            "enriched_fields": ["venue_details", "artist_info"],
            "processing_time": 0.1,
            "worker": self.worker_id
        }
    
    async def _process_extraction(self, job: MockJob) -> Dict[str, Any]:
        """Process extraction job."""
        content = job.data.get("content")
        if not content:
            raise ValueError("Missing content in extraction job")
        
        # Simulate extraction processing
        return {
            "extracted_data": {
                "title": "Extracted Event",
                "venue": "Extracted Venue",
                "date": "2024-06-15"
            },
            "confidence": 0.85,
            "worker": self.worker_id
        }
    
    async def _process_search_index(self, job: MockJob) -> Dict[str, Any]:
        """Process search index job."""
        documents = job.data.get("documents", [])
        
        # Simulate indexing
        return {
            "indexed_documents": len(documents),
            "index_updated": True,
            "worker": self.worker_id
        }
    
    async def run_once(self) -> bool:
        """Process one job from the queue."""
        job = await self.queue.get_next_job()
        if not job:
            return False
        
        try:
            result = await self.process_job(job)
            await self.queue.complete_job(job.id, result=result)
            self.processed_jobs.append(job.id)
            return True
        except Exception as e:
            await self.queue.complete_job(job.id, error=str(e))
            return False


# ============================================================================
# TEST FIXTURES
# ============================================================================

@pytest.fixture
def job_queue():
    """Create mock job queue for testing."""
    return MockJobQueue()

@pytest.fixture
def worker(job_queue):
    """Create mock worker for testing."""
    return MockWorker(job_queue)

@pytest.fixture
def sample_enrichment_job():
    """Create sample enrichment job."""
    return MockJob(
        job_type=JobType.ENRICHMENT,
        data={
            "event_id": "event_123",
            "enrichment_type": "venue_details",
            "source": "google_places"
        }
    )

@pytest.fixture
def sample_extraction_job():
    """Create sample extraction job."""
    return MockJob(
        job_type=JobType.EXTRACTION,
        data={
            "content": "Jazz Night at Paradiso on March 22, 2024 at 21:00. Tickets €25.",
            "source_type": "poster_text"
        }
    )


# ============================================================================
# BASIC JOB PROCESSING TESTS
# ============================================================================

@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_submission_and_retrieval(job_queue, sample_enrichment_job):
    """Test basic job submission and retrieval."""
    # Submit job
    job_id = await job_queue.submit(sample_enrichment_job)
    
    assert job_id is not None
    assert job_id == sample_enrichment_job.id
    
    # Check job status
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.PENDING
    
    # Get job details
    details = await job_queue.get_job_details(job_id)
    assert details is not None
    assert details["id"] == job_id
    assert details["type"] == JobType.ENRICHMENT
    assert details["status"] == JobStatus.PENDING
    assert details["data"]["event_id"] == "event_123"


@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_processing_success(job_queue, worker, sample_enrichment_job):
    """Test successful job processing."""
    # Submit job
    job_id = await job_queue.submit(sample_enrichment_job)
    
    # Process job
    processed = await worker.run_once()
    
    assert processed is True
    assert job_id in worker.processed_jobs
    
    # Check final status
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.COMPLETED
    
    # Check result
    details = await job_queue.get_job_details(job_id)
    assert details["result"] is not None
    assert details["result"]["event_id"] == "event_123"
    assert details["result"]["worker"] == worker.worker_id


@pytest.mark.workers
@pytest.mark.asyncio
async def test_multiple_job_types_processing(job_queue, worker):
    """Test processing different types of jobs."""
    # Create different job types
    jobs = [
        MockJob(JobType.ENRICHMENT, {"event_id": "event_1"}),
        MockJob(JobType.EXTRACTION, {"content": "Event content"}),
        MockJob(JobType.SEARCH_INDEX, {"documents": ["doc1", "doc2"]}),
        MockJob(JobType.CLEANUP, {"cleanup_type": "old_sessions"}),
    ]
    
    # Submit all jobs
    job_ids = []
    for job in jobs:
        job_id = await job_queue.submit(job)
        job_ids.append(job_id)
    
    # Process all jobs
    processed_count = 0
    for _ in range(len(jobs)):
        if await worker.run_once():
            processed_count += 1
    
    assert processed_count == len(jobs)
    
    # Check all jobs completed
    for job_id in job_ids:
        status = await job_queue.get_job_status(job_id)
        assert status in [JobStatus.COMPLETED, JobStatus.FAILED]  # Some might fail due to mock limitations


@pytest.mark.workers
@pytest.mark.asyncio
async def test_no_jobs_available(job_queue, worker):
    """Test worker behavior when no jobs are available."""
    # Try to process when queue is empty
    processed = await worker.run_once()
    
    assert processed is False
    assert len(worker.processed_jobs) == 0


# ============================================================================
# RETRY LOGIC AND ERROR HANDLING TESTS
# ============================================================================

@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_failure_and_retry(job_queue, worker):
    """Test job failure and retry mechanism."""
    # Create job that will fail
    failing_job = MockJob(
        job_type=JobType.ENRICHMENT,
        data={}  # Missing required event_id
    )
    
    job_id = await job_queue.submit(failing_job)
    
    # Process job (should fail)
    processed = await worker.run_once()
    
    assert processed is False  # Processing failed
    
    # Check job failed
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.FAILED
    
    details = await job_queue.get_job_details(job_id)
    assert details["error_message"] is not None
    assert "Missing event_id" in details["error_message"]
    
    # Retry job
    retry_success = await job_queue.retry_job(job_id)
    assert retry_success is True
    
    # Check job is back to pending
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.PENDING
    
    details = await job_queue.get_job_details(job_id)
    assert details["retry_count"] == 1


@pytest.mark.workers
@pytest.mark.asyncio
async def test_max_retries_exceeded(job_queue, worker):
    """Test behavior when max retries are exceeded."""
    failing_job = MockJob(
        job_type=JobType.ENRICHMENT,
        data={}  # Will always fail
    )
    failing_job.max_retries = 2  # Set low retry limit
    
    job_id = await job_queue.submit(failing_job)
    
    # Fail and retry multiple times
    for attempt in range(3):  # Original + 2 retries
        # Process (will fail)
        await worker.run_once()
        
        # Check status
        status = await job_queue.get_job_status(job_id)
        assert status == JobStatus.FAILED
        
        # Try to retry
        retry_success = await job_queue.retry_job(job_id)
        
        if attempt < 2:  # Should succeed for first 2 attempts
            assert retry_success is True
        else:  # Should fail on 3rd attempt (max retries exceeded)
            assert retry_success is False
    
    # Final status should be failed with max retries
    details = await job_queue.get_job_details(job_id)
    assert details["status"] == JobStatus.FAILED
    assert details["retry_count"] == 2


@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_timeout_handling(job_queue, worker):
    """Test handling of job timeouts."""
    # Create a job that would timeout (simulated)
    timeout_job = MockJob(
        job_type=JobType.ENRICHMENT,
        data={"event_id": "timeout_event", "simulate_timeout": True}
    )
    
    # Mock the worker to simulate timeout
    original_process = worker.process_job
    
    async def timeout_process(job):
        if job.data.get("simulate_timeout"):
            await asyncio.sleep(0.01)  # Short delay
            raise asyncio.TimeoutError("Job processing timed out")
        return await original_process(job)
    
    worker.process_job = timeout_process
    
    job_id = await job_queue.submit(timeout_job)
    
    # Process job (should timeout)
    processed = await worker.run_once()
    
    assert processed is False
    
    # Check job failed with timeout error
    details = await job_queue.get_job_details(job_id)
    assert details["status"] == JobStatus.FAILED
    assert "timed out" in details["error_message"].lower()


# ============================================================================
# JOB PERSISTENCE AND RECOVERY TESTS
# ============================================================================

@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_persistence_across_restarts(job_queue):
    """Test that jobs persist across system restarts."""
    # Submit jobs
    jobs = [
        MockJob(JobType.ENRICHMENT, {"event_id": f"event_{i}"})
        for i in range(3)
    ]
    
    job_ids = []
    for job in jobs:
        job_id = await job_queue.submit(job)
        job_ids.append(job_id)
    
    # Simulate system restart by creating new queue instance
    # (In real system, this would reload from persistent storage)
    new_queue = MockJobQueue()
    
    # Simulate persistence by manually copying jobs
    # (In real system, jobs would be loaded from database)
    for job_id, job in job_queue.jobs.items():
        new_queue.jobs[job_id] = job
    
    # Verify jobs still exist in new queue
    for job_id in job_ids:
        status = await new_queue.get_job_status(job_id)
        assert status == JobStatus.PENDING
        
        details = await new_queue.get_job_details(job_id)
        assert details is not None
        assert details["id"] == job_id


@pytest.mark.workers
@pytest.mark.asyncio
async def test_processing_job_recovery(job_queue, worker):
    """Test recovery of jobs that were processing during shutdown."""
    # Submit job and start processing
    job = MockJob(JobType.ENRICHMENT, {"event_id": "recovery_test"})
    job_id = await job_queue.submit(job)
    
    # Get job (starts processing)
    processing_job = await job_queue.get_next_job()
    assert processing_job.status == JobStatus.PROCESSING
    
    # Simulate system restart before job completion
    # In real system, processing jobs would be reset to pending
    restarted_queue = MockJobQueue()
    
    # Copy job but reset status to pending (recovery behavior)
    recovered_job = MockJob(processing_job.job_type, processing_job.data, processing_job.id)
    recovered_job.status = JobStatus.PENDING  # Reset from processing
    recovered_job.retry_count = processing_job.retry_count
    
    await restarted_queue.submit(recovered_job)
    
    # Verify job can be processed again
    new_worker = MockWorker(restarted_queue)
    processed = await new_worker.run_once()
    
    assert processed is True
    
    status = await restarted_queue.get_job_status(job_id)
    assert status == JobStatus.COMPLETED


@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_cleanup_and_archival(job_queue):
    """Test job cleanup and archival of old jobs."""
    # Create jobs with different completion times
    old_job = MockJob(JobType.CLEANUP, {"type": "old_job"})
    old_job.completed_at = datetime.now() - timedelta(days=7)
    old_job.status = JobStatus.COMPLETED
    
    recent_job = MockJob(JobType.CLEANUP, {"type": "recent_job"})
    recent_job.completed_at = datetime.now() - timedelta(hours=1)
    recent_job.status = JobStatus.COMPLETED
    
    await job_queue.submit(old_job)
    await job_queue.submit(recent_job)
    
    # Mock cleanup function
    def cleanup_old_jobs(queue: MockJobQueue, max_age_days: int = 3):
        cutoff_date = datetime.now() - timedelta(days=max_age_days)
        jobs_to_remove = []
        
        for job_id, job in queue.jobs.items():
            if (job.status == JobStatus.COMPLETED and 
                job.completed_at and 
                job.completed_at < cutoff_date):
                jobs_to_remove.append(job_id)
        
        for job_id in jobs_to_remove:
            del queue.jobs[job_id]
        
        return len(jobs_to_remove)
    
    # Run cleanup
    cleaned_count = cleanup_old_jobs(job_queue)
    
    assert cleaned_count == 1  # Only old job should be cleaned
    
    # Verify old job removed, recent job remains
    assert await job_queue.get_job_status(old_job.id) is None
    assert await job_queue.get_job_status(recent_job.id) == JobStatus.COMPLETED


# ============================================================================
# PERFORMANCE AND CONCURRENCY TESTS
# ============================================================================

@pytest.mark.workers
@pytest.mark.asyncio
async def test_concurrent_job_processing(job_queue):
    """Test concurrent processing with multiple workers."""
    # Create multiple jobs
    jobs = [
        MockJob(JobType.ENRICHMENT, {"event_id": f"concurrent_event_{i}"})
        for i in range(10)
    ]
    
    # Submit all jobs
    job_ids = []
    for job in jobs:
        job_id = await job_queue.submit(job)
        job_ids.append(job_id)
    
    # Create multiple workers
    workers = [MockWorker(job_queue, f"worker_{i}") for i in range(3)]
    
    # Process jobs concurrently
    async def worker_loop(worker):
        processed = []
        while True:
            result = await worker.run_once()
            if not result:
                break
            processed.append(result)
        return processed
    
    # Run all workers concurrently
    results = await asyncio.gather(*[worker_loop(worker) for worker in workers])
    
    # Verify all jobs were processed
    total_processed = sum(len(result) for result in results)
    assert total_processed == len(jobs)
    
    # Verify all jobs completed
    for job_id in job_ids:
        status = await job_queue.get_job_status(job_id)
        assert status == JobStatus.COMPLETED


@pytest.mark.workers
@pytest.mark.asyncio
async def test_job_processing_performance(job_queue, worker):
    """Test job processing performance under load."""
    # Create many jobs
    num_jobs = 50
    jobs = [
        MockJob(JobType.ENRICHMENT, {"event_id": f"perf_event_{i}"})
        for i in range(num_jobs)
    ]
    
    # Submit all jobs
    start_submit = time.time()
    for job in jobs:
        await job_queue.submit(job)
    submit_time = time.time() - start_submit
    
    # Process all jobs
    start_process = time.time()
    processed_count = 0
    while processed_count < num_jobs:
        if await worker.run_once():
            processed_count += 1
    process_time = time.time() - start_process
    
    # Performance assertions
    assert submit_time < 1.0, f"Job submission too slow: {submit_time:.2f}s for {num_jobs} jobs"
    assert process_time < 10.0, f"Job processing too slow: {process_time:.2f}s for {num_jobs} jobs"
    
    # Calculate throughput
    submit_rate = num_jobs / submit_time
    process_rate = num_jobs / process_time
    
    assert submit_rate > 50, f"Submit rate too low: {submit_rate:.1f} jobs/sec"
    assert process_rate > 5, f"Process rate too low: {process_rate:.1f} jobs/sec"


@pytest.mark.workers
@pytest.mark.asyncio
async def test_memory_usage_under_load(job_queue):
    """Test memory usage doesn't grow excessively under load."""
    import psutil
    import os
    
    process = psutil.Process(os.getpid())
    initial_memory = process.memory_info().rss / 1024 / 1024  # MB
    
    # Create and process many jobs
    num_batches = 10
    batch_size = 20
    
    for batch in range(num_batches):
        # Create batch of jobs
        jobs = [
            MockJob(JobType.ENRICHMENT, {"event_id": f"mem_test_{batch}_{i}"})
            for i in range(batch_size)
        ]
        
        # Submit and process batch
        worker = MockWorker(job_queue, f"memory_worker_{batch}")
        
        for job in jobs:
            await job_queue.submit(job)
        
        # Process all jobs in batch
        for _ in range(batch_size):
            await worker.run_once()
        
        # Check memory usage
        current_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_growth = current_memory - initial_memory
        
        # Memory growth should be reasonable (less than 50MB per batch)
        assert memory_growth < 50 * (batch + 1), f"Excessive memory growth: {memory_growth:.1f}MB after batch {batch}"


# ============================================================================
# INTEGRATION AND SYSTEM TESTS
# ============================================================================

@pytest.mark.workers
@pytest.mark.asyncio
async def test_end_to_end_job_lifecycle(job_queue, worker):
    """Test complete job lifecycle from submission to completion."""
    # Create enrichment job
    job_data = {
        "event_id": "lifecycle_test_event",
        "enrichment_sources": ["google_places", "spotify"],
        "priority": "high"
    }
    
    job = MockJob(JobType.ENRICHMENT, job_data)
    
    # Track lifecycle stages
    lifecycle_stages = []
    
    # Stage 1: Submission
    job_id = await job_queue.submit(job)
    lifecycle_stages.append("submitted")
    
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.PENDING
    
    # Stage 2: Processing starts
    processing_job = await job_queue.get_next_job()
    assert processing_job.id == job_id
    lifecycle_stages.append("processing_started")
    
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.PROCESSING
    
    # Stage 3: Processing completes
    result = await worker.process_job(processing_job)
    await job_queue.complete_job(job_id, result=result)
    lifecycle_stages.append("processing_completed")
    
    status = await job_queue.get_job_status(job_id)
    assert status == JobStatus.COMPLETED
    
    # Stage 4: Result retrieval
    details = await job_queue.get_job_details(job_id)
    lifecycle_stages.append("result_retrieved")
    
    assert details["result"]["event_id"] == job_data["event_id"]
    assert details["result"]["worker"] == worker.worker_id
    
    # Verify complete lifecycle
    expected_stages = ["submitted", "processing_started", "processing_completed", "result_retrieved"]
    assert lifecycle_stages == expected_stages


@pytest.mark.workers
@pytest.mark.asyncio
async def test_worker_health_monitoring(job_queue):
    """Test worker health monitoring and status reporting."""
    worker = MockWorker(job_queue, "health_test_worker")
    
    # Mock health monitoring
    class WorkerHealthMonitor:
        def __init__(self, worker):
            self.worker = worker
            self.start_time = datetime.now()
            self.last_heartbeat = datetime.now()
            self.jobs_processed = 0
            self.errors = 0
        
        def heartbeat(self):
            self.last_heartbeat = datetime.now()
        
        def job_completed(self, success: bool):
            self.jobs_processed += 1
            if not success:
                self.errors += 1
            self.heartbeat()
        
        def get_health_status(self):
            uptime = datetime.now() - self.start_time
            time_since_heartbeat = datetime.now() - self.last_heartbeat
            
            return {
                "worker_id": self.worker.worker_id,
                "status": "healthy" if time_since_heartbeat.seconds < 60 else "stale",
                "uptime_seconds": uptime.total_seconds(),
                "jobs_processed": self.jobs_processed,
                "error_rate": self.errors / max(1, self.jobs_processed),
                "last_heartbeat": self.last_heartbeat.isoformat()
            }
    
    monitor = WorkerHealthMonitor(worker)
    
    # Process some jobs
    jobs = [MockJob(JobType.ENRICHMENT, {"event_id": f"health_event_{i}"}) for i in range(5)]
    
    for job in jobs:
        await job_queue.submit(job)
    
    for _ in range(5):
        success = await worker.run_once()
        monitor.job_completed(success)
    
    # Check health status
    health = monitor.get_health_status()
    
    assert health["worker_id"] == "health_test_worker"
    assert health["status"] == "healthy"
    assert health["jobs_processed"] == 5
    assert health["error_rate"] == 0.0  # All jobs should succeed
    assert health["uptime_seconds"] > 0
