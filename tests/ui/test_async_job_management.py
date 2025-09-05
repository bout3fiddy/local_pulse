"""Tests for job management system.

Tests async job execution and tracking.
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from de_onderbuik_v3.core.jobs import (
    JobManager, 
    JobStatus, 
    Job,
    InMemoryJobStorage,
    JobStorage
)


@pytest.fixture
def job_manager():
    """Create job manager for testing."""
    return JobManager()


async def sample_handler(data, update_progress):
    """Sample job handler for testing."""
    await update_progress(50)
    await asyncio.sleep(0.1)
    await update_progress(100)
    return {"result": "success", "data": data}


async def failing_handler(data, update_progress):
    """Handler that always fails for testing."""
    await update_progress(25)
    raise ValueError("Test error")


async def long_handler(data, update_progress):
    """Long-running handler for testing cancellation."""
    for i in range(10):
        await update_progress(i * 10)
        await asyncio.sleep(0.1)
    return {"completed": True}


@pytest.mark.asyncio
async def test_job_creation(job_manager):
    """Test creating a new job."""
    job_manager.register_handler("test", sample_handler)
    
    job_id = await job_manager.create_job(
        job_type="test",
        data={"test": "data"},
        metadata={"key": "value"}
    )
    
    assert job_id is not None
    assert isinstance(job_id, str)
    
    # Check job was stored
    job = await job_manager.get_job(job_id)
    assert job is not None
    assert job.type == "test"
    assert job.status in [JobStatus.PENDING, JobStatus.PROCESSING]


@pytest.mark.asyncio
async def test_job_processing_success(job_manager):
    """Test successful job processing."""
    job_manager.register_handler("test", sample_handler)
    
    job_id = await job_manager.create_job(
        job_type="test",
        data={"test": "data"}
    )
    
    # Wait for processing
    await asyncio.sleep(0.3)
    
    job = await job_manager.get_job(job_id)
    assert job.status == JobStatus.COMPLETE
    assert job.progress == 100
    assert job.result == {"result": "success", "data": {"test": "data"}}


@pytest.mark.asyncio
async def test_job_processing_failure(job_manager):
    """Test job processing failure."""
    job_manager.register_handler("failing", failing_handler)
    
    job_id = await job_manager.create_job(
        job_type="failing",
        data={}
    )
    
    # Wait for processing
    await asyncio.sleep(0.2)
    
    job = await job_manager.get_job(job_id)
    assert job.status == JobStatus.ERROR
    assert job.error == "Test error"
    assert job.progress == 25  # Progress before error


@pytest.mark.asyncio
async def test_job_cancellation(job_manager):
    """Test job cancellation."""
    job_manager.register_handler("long", long_handler)
    
    job_id = await job_manager.create_job(
        job_type="long",
        data={}
    )
    
    # Wait a bit then cancel
    await asyncio.sleep(0.2)
    cancelled = await job_manager.cancel_job(job_id)
    assert cancelled
    
    # Wait for cancellation to process
    await asyncio.sleep(0.1)
    
    job = await job_manager.get_job(job_id)
    assert job.status == JobStatus.CANCELLED


@pytest.mark.asyncio
async def test_job_progress_updates(job_manager):
    """Test job progress updates."""
    progress_values = []
    
    async def tracking_handler(data, update_progress):
        for p in [10, 30, 60, 100]:
            await update_progress(p)
            progress_values.append(p)
            await asyncio.sleep(0.05)
        return {"done": True}
    
    job_manager.register_handler("tracking", tracking_handler)
    
    job_id = await job_manager.create_job("tracking", {})
    
    # Check progress during execution
    await asyncio.sleep(0.1)
    job = await job_manager.get_job(job_id)
    assert job.progress > 0
    
    # Wait for completion
    await asyncio.sleep(0.3)
    job = await job_manager.get_job(job_id)
    assert job.progress == 100
    assert progress_values == [10, 30, 60, 100]


@pytest.mark.asyncio
async def test_list_jobs(job_manager):
    """Test listing jobs with filters."""
    job_manager.register_handler("test", sample_handler)
    
    # Create multiple jobs
    job_ids = []
    for i in range(5):
        job_id = await job_manager.create_job(
            job_type="test",
            data={"index": i}
        )
        job_ids.append(job_id)
    
    # Wait for some to complete
    await asyncio.sleep(0.5)
    
    # List all jobs
    all_jobs = await job_manager.list_jobs()
    assert len(all_jobs) >= 5
    
    # List by status
    complete_jobs = await job_manager.list_jobs(status=JobStatus.COMPLETE)
    assert all(j.status == JobStatus.COMPLETE for j in complete_jobs)
    
    # List by type
    test_jobs = await job_manager.list_jobs(job_type="test")
    assert all(j.type == "test" for j in test_jobs)


@pytest.mark.asyncio
async def test_job_cleanup(job_manager):
    """Test cleaning up old jobs."""
    job_manager.register_handler("test", sample_handler)
    
    # Create job and complete it
    job_id = await job_manager.create_job("test", {})
    await asyncio.sleep(0.3)
    
    # Modify job creation time to make it old
    job = await job_manager.get_job(job_id)
    job.created_at = datetime.now() - timedelta(days=10)
    await job_manager.storage.save_job(job)
    
    # Clean up old jobs
    deleted = await job_manager.cleanup_old_jobs(days=7)
    assert deleted == 1
    
    # Job should be gone
    job = await job_manager.get_job(job_id)
    assert job is None


def test_job_to_dict():
    """Test job serialization."""
    job = Job(
        id="test-123",
        type="test",
        status=JobStatus.PROCESSING,
        progress=50,
        result={"key": "value"},
        error=None,
        metadata={"meta": "data"}
    )
    
    job_dict = job.to_dict()
    
    assert job_dict["id"] == "test-123"
    assert job_dict["type"] == "test"
    assert job_dict["status"] == "processing"
    assert job_dict["progress"] == 50
    assert job_dict["result"] == {"key": "value"}
    assert job_dict["metadata"] == {"meta": "data"}
    assert "created_at" in job_dict
    assert "updated_at" in job_dict


def test_job_manager_stats(job_manager):
    """Test getting job manager statistics."""
    job_manager.register_handler("test1", sample_handler)
    job_manager.register_handler("test2", sample_handler)
    
    stats = job_manager.get_stats()
    
    assert stats["active_workers"] == 0
    assert "test1" in stats["registered_handlers"]
    assert "test2" in stats["registered_handlers"]
    assert stats["storage_type"] == "InMemoryJobStorage"


@pytest.mark.asyncio
async def test_in_memory_storage():
    """Test in-memory job storage."""
    storage = InMemoryJobStorage()
    
    # Create and save job
    job = Job(
        id="test-123",
        type="test",
        status=JobStatus.PENDING
    )
    
    await storage.save_job(job)
    
    # Retrieve job
    retrieved = await storage.get_job("test-123")
    assert retrieved is not None
    assert retrieved.id == "test-123"
    
    # List jobs
    jobs = await storage.list_jobs()
    assert len(jobs) == 1
    
    # Delete job
    deleted = await storage.delete_job("test-123")
    assert deleted
    
    # Job should be gone
    retrieved = await storage.get_job("test-123")
    assert retrieved is None


@pytest.mark.asyncio
async def test_storage_filtering():
    """Test job storage filtering."""
    storage = InMemoryJobStorage()
    
    # Create jobs with different statuses and types
    for i in range(10):
        job = Job(
            id=f"job-{i}",
            type="type1" if i < 5 else "type2",
            status=JobStatus.COMPLETE if i % 2 == 0 else JobStatus.ERROR
        )
        await storage.save_job(job)
    
    # Filter by status
    complete_jobs = await storage.list_jobs(status=JobStatus.COMPLETE)
    assert len(complete_jobs) == 5
    assert all(j.status == JobStatus.COMPLETE for j in complete_jobs)
    
    # Filter by type
    type1_jobs = await storage.list_jobs(job_type="type1")
    assert len(type1_jobs) == 5
    assert all(j.type == "type1" for j in type1_jobs)
    
    # Filter with limit
    limited_jobs = await storage.list_jobs(limit=3)
    assert len(limited_jobs) == 3
