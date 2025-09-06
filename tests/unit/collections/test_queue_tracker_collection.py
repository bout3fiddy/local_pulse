"""
Tests for Queue Tracker Collection

Purpose:
    Comprehensive test coverage for job status tracking
    including job lifecycle management and queue metrics.

Test Coverage:
    - Job status tracking and updates
    - Job lifecycle management
    - Queue metrics calculation
    - Organizer job filtering
    - Error handling and data validation
    - Job status transitions

Navigation Guide:
    1. Job tracking tests (lines 40-140)
    2. Job status retrieval tests (lines 141-200)
    3. Queue metrics tests (lines 201-280)
    4. Organizer filtering tests (lines 281-340)
    5. Error handling tests (lines 341-400)
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
import json

from de_onderbuik_v4.core.collections.queue_tracker_collection import (
    QueueTrackerCollection, JobTracking, JobStatusEnum, QueueMetrics
)


@pytest.fixture
async def mock_db_manager():
    """Mock ChromaDB manager."""
    db_manager = MagicMock()
    
    # Mock collection
    mock_collection = AsyncMock()
    db_manager.get_collection.return_value = mock_collection
    
    return db_manager, mock_collection


@pytest.fixture
async def queue_tracker(mock_db_manager):
    """Create queue tracker with mocked dependencies."""
    db_manager, mock_collection = mock_db_manager
    
    tracker = QueueTrackerCollection(db_manager)
    await tracker.initialize()
    
    return tracker, mock_collection


class TestJobTracking:
    """Test job status tracking functionality."""

    @pytest.mark.asyncio
    async def test_track_new_job(self, queue_tracker):
        """Test tracking a new job."""
        tracker, mock_collection = queue_tracker
        
        # Mock no existing job
        mock_collection.get.return_value = MagicMock(ids=[])
        mock_collection.add.return_value = None
        
        # Track new job
        success = await tracker.track_job(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.PENDING,
            input_data={"event_id": "evt_456"},
            organizer_id="org_789",
            event_id="evt_456"
        )
        
        assert success is True
        
        # Verify add was called correctly
        mock_collection.add.assert_called_once()
        call_args = mock_collection.add.call_args
        
        assert call_args[1]["ids"] == ["job_123"]
        
        # Check metadata content
        metadata = call_args[1]["metadatas"][0]
        assert metadata["job_id"] == "job_123"
        assert metadata["job_type"] == "enrichment"
        assert metadata["status"] == "pending"
        assert metadata["organizer_id"] == "org_789"
        assert metadata["event_id"] == "evt_456"
        
        # Check document content
        document_data = json.loads(call_args[1]["documents"][0])
        assert document_data["input"]["event_id"] == "evt_456"

    @pytest.mark.asyncio
    async def test_track_job_status_update(self, queue_tracker):
        """Test updating existing job status."""
        tracker, mock_collection = queue_tracker
        
        # Mock existing job
        existing_metadata = {
            "job_id": "job_123",
            "job_type": "enrichment",
            "status": "pending",
            "created_at": datetime.now().isoformat(),
            "started_at": None,
            "completed_at": None,
            "cost": 0.0
        }
        existing_document = json.dumps({"input": {"event_id": "evt_456"}})
        
        mock_collection.get.return_value = MagicMock(
            ids=["job_123"],
            metadatas=[existing_metadata],
            documents=[existing_document]
        )
        mock_collection.update.return_value = None
        
        # Update job to processing
        success = await tracker.track_job(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.PROCESSING,
            cost=0.005
        )
        
        assert success is True
        
        # Verify update was called
        mock_collection.update.assert_called_once()
        call_args = mock_collection.update.call_args
        
        # Check that started_at was set
        updated_metadata = call_args[1]["metadatas"][0]
        assert updated_metadata["status"] == "processing"
        assert updated_metadata["started_at"] is not None
        assert updated_metadata["cost"] == 0.005

    @pytest.mark.asyncio
    async def test_track_job_completion(self, queue_tracker):
        """Test job completion tracking with timing."""
        tracker, mock_collection = queue_tracker
        
        # Mock job in processing state
        start_time = datetime.now() - timedelta(minutes=2)
        existing_metadata = {
            "job_id": "job_123",
            "job_type": "enrichment",
            "status": "processing",
            "created_at": (datetime.now() - timedelta(minutes=5)).isoformat(),
            "started_at": start_time.isoformat(),
            "completed_at": None,
            "cost": 0.005
        }
        existing_document = json.dumps({"input": {"event_id": "evt_456"}})
        
        mock_collection.get.return_value = MagicMock(
            ids=["job_123"],
            metadatas=[existing_metadata],
            documents=[existing_document]
        )
        mock_collection.update.return_value = None
        
        # Complete the job
        success = await tracker.track_job(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.COMPLETED,
            output_data={"venue_data": {"name": "Jazz Cafe"}},
            cost=0.025
        )
        
        assert success is True
        
        # Verify completion tracking
        call_args = mock_collection.update.call_args
        updated_metadata = call_args[1]["metadatas"][0]
        
        assert updated_metadata["status"] == "completed"
        assert updated_metadata["completed_at"] is not None
        assert updated_metadata["processing_time_ms"] is not None
        assert updated_metadata["cost"] == 0.025
        
        # Check output data was stored
        updated_document = json.loads(call_args[1]["documents"][0])
        assert updated_document["output"]["venue_data"]["name"] == "Jazz Cafe"

    @pytest.mark.asyncio
    async def test_track_job_failure(self, queue_tracker):
        """Test job failure tracking with error."""
        tracker, mock_collection = queue_tracker
        
        # Mock existing job
        existing_metadata = {
            "job_id": "job_123",
            "status": "processing",
            "started_at": datetime.now().isoformat()
        }
        existing_document = json.dumps({"input": {"event_id": "evt_456"}})
        
        mock_collection.get.return_value = MagicMock(
            ids=["job_123"],
            metadatas=[existing_metadata],
            documents=[existing_document]
        )
        mock_collection.update.return_value = None
        
        # Fail the job
        success = await tracker.track_job(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.FAILED,
            error="API rate limit exceeded"
        )
        
        assert success is True
        
        # Verify error tracking
        call_args = mock_collection.update.call_args
        updated_metadata = call_args[1]["metadatas"][0]
        
        assert updated_metadata["status"] == "failed"
        assert updated_metadata["has_error"] is True
        
        # Check error message was stored
        updated_document = json.loads(call_args[1]["documents"][0])
        assert updated_document["error"] == "API rate limit exceeded"


class TestJobStatusRetrieval:
    """Test job status retrieval functionality."""

    @pytest.mark.asyncio
    async def test_get_job_status_success(self, queue_tracker):
        """Test successful job status retrieval."""
        tracker, mock_collection = queue_tracker
        
        # Mock job data
        now = datetime.now()
        started_time = now - timedelta(minutes=2)
        completed_time = now
        
        metadata = {
            "job_id": "job_123",
            "job_type": "enrichment",
            "status": "completed",
            "created_at": (now - timedelta(minutes=5)).isoformat(),
            "started_at": started_time.isoformat(),
            "completed_at": completed_time.isoformat(),
            "processing_time_ms": 120000.0,
            "retry_count": 1,
            "cost": 0.025,
            "organizer_id": "org_789",
            "event_id": "evt_456"
        }
        document = json.dumps({
            "input": {"event_id": "evt_456"},
            "output": {"venue_data": {"name": "Jazz Cafe"}},
            "error": None
        })
        
        mock_collection.get.return_value = MagicMock(
            ids=["job_123"],
            metadatas=[metadata],
            documents=[document]
        )
        
        # Get job status
        job = await tracker.get_job_status("job_123")
        
        assert job is not None
        assert job.job_id == "job_123"
        assert job.job_type == "enrichment"
        assert job.status == JobStatusEnum.COMPLETED
        assert job.processing_time_ms == 120000.0
        assert job.retry_count == 1
        assert job.cost == 0.025
        assert job.organizer_id == "org_789"
        assert job.event_id == "evt_456"
        assert job.input_data["event_id"] == "evt_456"
        assert job.output_data["venue_data"]["name"] == "Jazz Cafe"

    @pytest.mark.asyncio
    async def test_get_job_status_not_found(self, queue_tracker):
        """Test job status retrieval for non-existent job."""
        tracker, mock_collection = queue_tracker
        
        # Mock no job found
        mock_collection.get.return_value = MagicMock(ids=[])
        
        # Get job status
        job = await tracker.get_job_status("nonexistent_job")
        
        assert job is None

    @pytest.mark.asyncio
    async def test_get_job_status_error_handling(self, queue_tracker):
        """Test error handling in job status retrieval."""
        tracker, mock_collection = queue_tracker
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Should return None, not raise exception
        job = await tracker.get_job_status("job_123")
        
        assert job is None


class TestQueueMetrics:
    """Test queue metrics calculation."""

    @pytest.mark.asyncio
    async def test_get_queue_metrics_comprehensive(self, queue_tracker):
        """Test comprehensive queue metrics calculation."""
        tracker, mock_collection = queue_tracker
        
        # Mock various job statuses
        now = datetime.now()
        mock_collection.get.return_value = MagicMock(
            ids=["job1", "job2", "job3", "job4", "job5"],
            metadatas=[
                {
                    "status": "pending",
                    "processing_time_ms": None,
                    "retry_count": 0,
                    "cost": 0.0
                },
                {
                    "status": "processing",
                    "processing_time_ms": None,
                    "retry_count": 0,
                    "cost": 0.005
                },
                {
                    "status": "completed",
                    "processing_time_ms": 1500.0,
                    "retry_count": 0,
                    "cost": 0.025
                },
                {
                    "status": "completed",
                    "processing_time_ms": 2500.0,
                    "retry_count": 1,
                    "cost": 0.030
                },
                {
                    "status": "failed",
                    "processing_time_ms": 500.0,
                    "retry_count": 2,
                    "cost": 0.010
                }
            ]
        )
        
        # Get queue metrics
        metrics = await tracker.get_queue_metrics(hours=24)
        
        assert metrics.total_jobs == 5
        assert metrics.pending_jobs == 1
        assert metrics.processing_jobs == 1
        assert metrics.completed_jobs == 2
        assert metrics.failed_jobs == 1
        assert metrics.avg_processing_time_ms == 1500.0  # (1500 + 2500 + 500) / 3
        assert metrics.success_rate == 66.67  # 2 completed / 3 finished * 100 (rounded)
        assert metrics.retry_rate == 40.0  # 2 jobs with retries / 5 total * 100
        assert metrics.total_cost == 0.070

    @pytest.mark.asyncio
    async def test_get_queue_metrics_empty(self, queue_tracker):
        """Test queue metrics with no jobs."""
        tracker, mock_collection = queue_tracker
        
        # Mock no jobs
        mock_collection.get.return_value = MagicMock(ids=[])
        
        # Get queue metrics
        metrics = await tracker.get_queue_metrics()
        
        assert metrics.total_jobs == 0
        assert metrics.pending_jobs == 0
        assert metrics.processing_jobs == 0
        assert metrics.completed_jobs == 0
        assert metrics.failed_jobs == 0
        assert metrics.avg_processing_time_ms == 0
        assert metrics.success_rate == 0
        assert metrics.retry_rate == 0
        assert metrics.total_cost == 0

    @pytest.mark.asyncio
    async def test_queue_metrics_time_filter(self, queue_tracker):
        """Test queue metrics time filtering."""
        tracker, mock_collection = queue_tracker
        
        # Get metrics for 12 hours
        await tracker.get_queue_metrics(hours=12)
        
        # Verify time filter
        call_args = mock_collection.get.call_args
        where_clause = call_args[1]["where"]
        
        assert "created_at" in where_clause
        assert "$gte" in where_clause["created_at"]


class TestOrganizerFiltering:
    """Test organizer-specific job filtering."""

    @pytest.mark.asyncio
    async def test_get_jobs_by_organizer(self, queue_tracker):
        """Test retrieving jobs for specific organizer."""
        tracker, mock_collection = queue_tracker
        
        # Mock organizer jobs
        now = datetime.now()
        mock_collection.get.return_value = MagicMock(
            ids=["job1", "job2"],
            metadatas=[
                {
                    "job_id": "job1",
                    "job_type": "enrichment",
                    "status": "completed",
                    "created_at": now.isoformat(),
                    "started_at": (now - timedelta(minutes=5)).isoformat(),
                    "completed_at": now.isoformat(),
                    "processing_time_ms": 300000.0,
                    "retry_count": 0,
                    "cost": 0.025,
                    "organizer_id": "org_123",
                    "event_id": "evt_456"
                },
                {
                    "job_id": "job2", 
                    "job_type": "extraction",
                    "status": "failed",
                    "created_at": (now - timedelta(hours=1)).isoformat(),
                    "started_at": (now - timedelta(hours=1)).isoformat(),
                    "completed_at": (now - timedelta(minutes=55)).isoformat(),
                    "processing_time_ms": 5000.0,
                    "retry_count": 1,
                    "cost": 0.001,
                    "organizer_id": "org_123",
                    "event_id": "evt_789"
                }
            ],
            documents=[
                json.dumps({"input": {"event_id": "evt_456"}, "output": {"success": True}}),
                json.dumps({"input": {"text": "event data"}, "error": "Processing failed"})
            ]
        )
        
        # Get jobs for organizer
        jobs = await tracker.get_jobs_by_organizer("org_123", limit=50)
        
        assert len(jobs) == 2
        
        # Check first job (should be most recent due to sorting)
        job1 = jobs[0]
        assert job1.job_id == "job1"
        assert job1.status == JobStatusEnum.COMPLETED
        assert job1.organizer_id == "org_123"
        assert job1.output_data["success"] is True
        
        # Check second job
        job2 = jobs[1]
        assert job2.job_id == "job2"
        assert job2.status == JobStatusEnum.FAILED
        assert job2.error == "Processing failed"

    @pytest.mark.asyncio
    async def test_get_jobs_by_organizer_empty(self, queue_tracker):
        """Test getting jobs for organizer with no jobs."""
        tracker, mock_collection = queue_tracker
        
        # Mock no jobs
        mock_collection.get.return_value = MagicMock(ids=[])
        
        # Get jobs for organizer
        jobs = await tracker.get_jobs_by_organizer("org_empty")
        
        assert len(jobs) == 0

    @pytest.mark.asyncio
    async def test_get_jobs_by_organizer_filter(self, queue_tracker):
        """Test organizer filtering in database query."""
        tracker, mock_collection = queue_tracker
        
        # Get jobs for organizer
        await tracker.get_jobs_by_organizer("org_123", limit=25)
        
        # Verify organizer filter
        call_args = mock_collection.get.call_args
        where_clause = call_args[1]["where"]
        
        assert where_clause["organizer_id"] == "org_123"
        assert call_args[1]["limit"] == 25


class TestJobTrackingModel:
    """Test JobTracking model functionality."""

    def test_job_tracking_creation(self):
        """Test JobTracking creation and defaults."""
        now = datetime.now()
        job = JobTracking(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.PENDING,
            created_at=now
        )
        
        assert job.job_id == "job_123"
        assert job.job_type == "enrichment"
        assert job.status == JobStatusEnum.PENDING
        assert job.created_at == now
        assert job.started_at is None
        assert job.completed_at is None
        assert job.retry_count == 0
        assert job.cost == 0.0

    def test_job_tracking_metadata_conversion(self):
        """Test metadata conversion."""
        now = datetime.now()
        started = now + timedelta(minutes=1)
        completed = now + timedelta(minutes=5)
        
        job = JobTracking(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.COMPLETED,
            created_at=now,
            started_at=started,
            completed_at=completed,
            processing_time_ms=240000.0,
            retry_count=1,
            cost=0.025,
            organizer_id="org_456",
            event_id="evt_789",
            error="Test error"
        )
        
        metadata = job.to_metadata()
        
        assert metadata["job_id"] == "job_123"
        assert metadata["job_type"] == "enrichment"
        assert metadata["status"] == "completed"
        assert metadata["created_at"] == now.isoformat()
        assert metadata["started_at"] == started.isoformat()
        assert metadata["completed_at"] == completed.isoformat()
        assert metadata["processing_time_ms"] == 240000.0
        assert metadata["retry_count"] == 1
        assert metadata["cost"] == 0.025
        assert metadata["organizer_id"] == "org_456"
        assert metadata["event_id"] == "evt_789"
        assert metadata["has_error"] is True

    def test_job_tracking_document_serialization(self):
        """Test document serialization."""
        job = JobTracking(
            job_id="job_123",
            job_type="enrichment", 
            status=JobStatusEnum.COMPLETED,
            created_at=datetime.now(),
            input_data={"event_id": "evt_456"},
            output_data={"venue_data": {"name": "Jazz Cafe"}},
            error="Processing error"
        )
        
        document = job.to_document()
        
        # Should be valid JSON
        data = json.loads(document)
        assert data["input"]["event_id"] == "evt_456"
        assert data["output"]["venue_data"]["name"] == "Jazz Cafe"
        assert data["error"] == "Processing error"

    def test_job_status_enum_values(self):
        """Test that all expected job statuses are available."""
        expected_statuses = [
            "pending", "processing", "completed", "failed", "retrying", "dead_letter"
        ]
        
        for expected_status in expected_statuses:
            # Should not raise ValueError
            status = JobStatusEnum(expected_status)
            assert status.value == expected_status


class TestErrorHandling:
    """Test error handling and edge cases."""

    @pytest.mark.asyncio
    async def test_track_job_database_error(self, queue_tracker):
        """Test handling of database errors during job tracking."""
        tracker, mock_collection = queue_tracker
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Should return False, not raise exception
        success = await tracker.track_job(
            job_id="job_123",
            job_type="enrichment",
            status=JobStatusEnum.PENDING
        )
        
        assert success is False

    @pytest.mark.asyncio
    async def test_get_queue_metrics_database_error(self, queue_tracker):
        """Test handling of database errors in queue metrics."""
        tracker, mock_collection = queue_tracker
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Should return empty metrics, not crash
        metrics = await tracker.get_queue_metrics()
        
        assert metrics.total_jobs == 0
        assert metrics.success_rate == 0
        assert metrics.total_cost == 0
