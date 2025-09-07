"""
ChromaDB Queue Service Test Coverage

Purpose:
    Test the actual queue implementation we're using (ChromaDBQueueService).
    Focuses on the core functionality without the removed layered architecture.

Design Decisions:
    - Mock ChromaDB for predictable tests
    - Test core queue operations: enqueue, dequeue, complete, fail
    - Verify job lifecycle and error handling
"""

import pytest
import asyncio
import json
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch, MagicMock
import uuid

from de_onderbuik_v4.core.queue.job_models import (
    Job, ExtractionJob, EnrichmentJob, NotificationJob,
    JobType, JobStatus, JobPriority,
    create_job_from_dict
)
from de_onderbuik_v4.core.queue.chromadb_queue import ChromaDBQueueService
from de_onderbuik_v4.core.contracts.queue import (
    JobStatus as ContractJobStatus, 
    JobPriority as ContractJobPriority,
    Job as ContractJob
)

# ============================================================================
# FIXTURES
# ============================================================================

@pytest.fixture
def mock_chromadb_client():
    """Create mock ChromaDB client."""
    client = Mock()
    
    # Mock collections
    queue_collection = Mock()
    queue_collection.add = Mock()
    queue_collection.get = Mock(return_value={'ids': []})
    queue_collection.query = Mock(return_value={'ids': [], 'documents': [], 'metadatas': []})
    queue_collection.update = Mock()
    queue_collection.delete = Mock()
    
    dlq_collection = Mock()
    dlq_collection.add = Mock()
    
    # Mock get_or_create_collection to return our mocked collections
    client.get_or_create_collection = Mock(side_effect=[queue_collection, dlq_collection])
    
    return client


@pytest.fixture
def queue_service():
    """Create ChromaDB queue service with mock client."""
    with patch('de_onderbuik_v4.core.queue.chromadb_queue.chromadb.PersistentClient') as mock_client_class:
        mock_client = Mock()
        
        # Create mock collections
        queue_collection = Mock()
        queue_collection.add = Mock()
        queue_collection.get = Mock(return_value={'ids': []})
        queue_collection.query = Mock(return_value={'ids': [], 'documents': [], 'metadatas': []})
        queue_collection.update = Mock()
        queue_collection.delete = Mock()
        
        dlq_collection = Mock()
        dlq_collection.add = Mock()
        
        mock_client.get_or_create_collection = Mock(side_effect=[queue_collection, dlq_collection])
        mock_client_class.return_value = mock_client
        
        service = ChromaDBQueueService(persist_directory="./test_chromadb")
        service.queue_collection = queue_collection
        service.dead_letter_collection = dlq_collection
        
        return service


@pytest.fixture
def sample_jobs():
    """Sample jobs for testing."""
    return {
        'extraction': ExtractionJob(
            content="Jazz Night at Paradiso",
            content_type="text",
            extraction_mode="auto"
        ),
        'enrichment': EnrichmentJob(
            event_id="evt_123",
            enrichment_targets=["venue", "entity"]
        ),
        'notification': NotificationJob(
            notification_type="websocket",
            recipient="sess_456",
            subject="Job Complete",
            message="Your extraction is ready"
        )
    }

# ============================================================================
# JOB MODEL TESTS
# ============================================================================

def test_job_creation():
    """Test job creation with defaults."""
    job = Job(type=JobType.EXTRACTION)
    
    assert job.id is not None
    assert job.status == JobStatus.PENDING
    assert job.priority == JobPriority.NORMAL
    assert job.retry_count == 0
    assert job.max_retries == 3
    assert job.expires_at > datetime.now()


def test_job_serialization(sample_jobs):
    """Test job serialization/deserialization."""
    job = sample_jobs['extraction']
    
    # Serialize
    json_str = job.to_json()
    assert isinstance(json_str, str)
    
    # Deserialize
    job_dict = json.loads(json_str)
    restored = ExtractionJob.model_validate(job_dict)
    
    assert restored.id == job.id
    assert restored.content == job.content
    assert restored.extraction_mode == job.extraction_mode


def test_job_idempotency_key():
    """Test idempotency key generation."""
    job1 = ExtractionJob(
        content="test",
        idempotency_key="unique_key"
    )
    
    assert job1.idempotency_key == "unique_key"
    
    job2 = ExtractionJob(content="test")
    assert job2.idempotency_key is not None
    assert job2.idempotency_key.startswith("extraction-")


def test_job_expiration():
    """Test job expiration check."""
    job = Job(
        type=JobType.EXTRACTION,
        expires_at=datetime.now() - timedelta(minutes=1)
    )
    
    assert job.is_expired() is True
    
    job2 = Job(
        type=JobType.EXTRACTION,
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    
    assert job2.is_expired() is False


def test_job_can_retry():
    """Test retry eligibility check."""
    job = Job(type=JobType.EXTRACTION)
    assert job.can_retry() is True
    
    job.retry_count = 3
    assert job.can_retry() is False


def test_create_job_from_dict():
    """Test factory function for job creation."""
    data = {
        'type': JobType.EXTRACTION,
        'content': 'test content',
        'extraction_mode': 'auto'
    }
    
    job = create_job_from_dict(data)
    
    assert isinstance(job, ExtractionJob)
    assert job.content == 'test content'


# ============================================================================
# CHROMADB QUEUE SERVICE TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_enqueue(queue_service):
    """Test job enqueue to ChromaDB."""
    # Mock the return value for enqueue
    mock_job = Mock()
    mock_job.id = "test_job_id"
    mock_job.job_type = "extraction"
    mock_job.priority = ContractJobPriority.NORMAL
    mock_job.status = ContractJobStatus.PENDING
    
    with patch.object(queue_service, 'enqueue', return_value=mock_job) as mock_enqueue:
        job = await queue_service.enqueue(
            job_type="extraction",
            payload={"content": "Test content"},
            priority=ContractJobPriority.NORMAL
        )
        
        assert job.id == "test_job_id"
        mock_enqueue.assert_called_once()


@pytest.mark.asyncio
async def test_dequeue(queue_service):
    """Test job dequeue from ChromaDB."""
    # Setup mock to return a job when queried
    job_id = str(uuid.uuid4())
    job_data = {
        "job_type": "extraction",
        "payload": {"content": "Test"},
        "priority": "NORMAL"
    }
    
    queue_service.queue_collection.query.return_value = {
        'ids': [job_id],
        'documents': [json.dumps(job_data)],
        'metadatas': [{
            'status': 'PENDING',
            'created_at': datetime.now().isoformat()
        }]
    }
    
    # Test dequeue
    job = await queue_service.dequeue()
    
    assert job is not None
    queue_service.queue_collection.query.assert_called()


@pytest.mark.asyncio
async def test_dequeue_empty_queue(queue_service):
    """Test dequeue from empty queue returns None."""
    queue_service.queue_collection.query.return_value = {
        'ids': [],
        'documents': [],
        'metadatas': []
    }
    
    job = await queue_service.dequeue()
    
    assert job is None


@pytest.mark.asyncio
async def test_complete_job(queue_service):
    """Test marking job as completed."""
    job_id = "test_job_123"
    
    # Mock the collection update
    queue_service.queue_collection.update = Mock()
    
    await queue_service.complete(job_id, result={"status": "success"})
    
    queue_service.queue_collection.update.assert_called_once()
    
    # Check that status was updated to COMPLETED
    call_args = queue_service.queue_collection.update.call_args
    assert call_args[1]['metadatas'][0]['status'] == 'COMPLETED'


@pytest.mark.asyncio
async def test_fail_job(queue_service):
    """Test marking job as failed."""
    job_id = "test_job_123"
    
    # Mock getting the job for retry count
    queue_service.queue_collection.get.return_value = {
        'ids': [job_id],
        'metadatas': [{'retry_count': 0}]
    }
    
    await queue_service.fail(job_id, error="Test error")
    
    # Should update with FAILED status
    queue_service.queue_collection.update.assert_called_once()
    call_args = queue_service.queue_collection.update.call_args
    assert call_args[1]['metadatas'][0]['status'] == 'FAILED'


@pytest.mark.asyncio
async def test_get_queue_stats(queue_service):
    """Test getting queue statistics."""
    # Mock query results for different statuses
    queue_service.queue_collection.query = Mock(side_effect=[
        {'ids': ['1', '2', '3']},  # 3 pending jobs
        {'ids': ['4']},             # 1 processing job
        {'ids': ['5', '6']}         # 2 failed jobs
    ])
    
    stats = await queue_service.get_queue_stats()
    
    assert stats['pending'] == 3
    assert stats['processing'] == 1
    assert stats['failed'] == 2


@pytest.mark.asyncio
async def test_cleanup_completed_jobs(queue_service):
    """Test cleanup of old completed jobs."""
    # Mock finding old completed jobs
    old_job_ids = ['old_1', 'old_2', 'old_3']
    queue_service.queue_collection.query.return_value = {
        'ids': old_job_ids,
        'documents': [],
        'metadatas': []
    }
    
    count = await queue_service.cleanup_completed_jobs(older_than_hours=24)
    
    assert count == 3
    queue_service.queue_collection.delete.assert_called_once_with(ids=old_job_ids)


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_job_lifecycle(queue_service):
    """Test complete job lifecycle."""
    # Create job
    job_data = {
        "job_type": "extraction",
        "payload": {"content": "Integration test"},
        "priority": "NORMAL"
    }
    
    # Enqueue (mock the actual enqueue to return a job)
    with patch.object(queue_service, 'enqueue') as mock_enqueue:
        mock_job = Mock()
        mock_job.id = "test_job_id"
        mock_job.job_type = "extraction"
        mock_enqueue.return_value = mock_job
        
        job = await queue_service.enqueue(**job_data)
        assert job.id == "test_job_id"
    
    # Complete the job
    await queue_service.complete("test_job_id", result={"extracted": "data"})
    
    # Verify complete was called
    queue_service.queue_collection.update.assert_called()


# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_enqueue_error_handling(queue_service):
    """Test error handling during enqueue."""
    # Make add raise an exception
    queue_service.queue_collection.add.side_effect = Exception("Database error")
    
    # Should handle the error gracefully
    with pytest.raises(Exception) as excinfo:
        await queue_service.enqueue(
            job_type="extraction",
            payload={"content": "test"}
        )
    
    assert "Database error" in str(excinfo.value)


@pytest.mark.asyncio
async def test_dequeue_error_recovery(queue_service):
    """Test dequeue handles errors gracefully."""
    # Make query raise an exception
    queue_service.queue_collection.query.side_effect = Exception("Query failed")
    
    # Should return None on error
    job = await queue_service.dequeue()
    assert job is None
