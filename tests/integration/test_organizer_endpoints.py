"""
Ingestion Endpoint Integration Tests

Purpose:
    Comprehensive test coverage for the ingestion endpoints.
    Tests file upload validation, text ingestion, and queue integration.

Critical Components:
    - TestIngestionEndpoint: Main test class
    - File upload validation tests
    - Text ingestion tests
    - Error handling tests

Navigation Guide:
    1. Test setup and fixtures (lines 30-80)
    2. File upload tests (lines 81-150)
    3. Text ingestion tests (lines 151-200)
    4. Validation error tests (lines 201-250)
    5. Status checking tests (lines 251-300)

Design Decisions:
    - Use pytest-asyncio for async testing
    - Mock external dependencies (ChromaDB, OpenRouter)
    - Test both success and failure scenarios
    - Trade-off: Comprehensive coverage vs test execution time

Dependencies:
    - Used by: CI/CD pipeline, local testing
    - Depends on: pytest, httpx, FastAPI TestClient
    - External: None (mocked)

Example Usage:
    pytest tests/integration/test_ingestion.py -v
    
    # Run specific test
    pytest tests/integration/test_ingestion.py::test_image_upload -v

Performance Notes:
    - Test execution: 2-5s per test
    - Mock overhead: <10ms per test
    - File processing simulation: 50-100ms
"""

import pytest
import asyncio
import base64
import io
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from PIL import Image

from de_onderbuik_v4.api.main_app import create_app
from de_onderbuik_v4.api.models.ingestion import ContentType, ExtractionMode

# ============================================================================
# TEST FIXTURES
# ============================================================================

@pytest.fixture
def app():
    """Create test FastAPI application."""
    return create_app()

@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)

@pytest.fixture
def sample_image_bytes():
    """Create sample image bytes for testing."""
    # Create a simple 100x100 red image
    img = Image.new('RGB', (100, 100), color='red')
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    return img_bytes.getvalue()

@pytest.fixture
def sample_base64_image(sample_image_bytes):
    """Create base64 encoded image for testing."""
    return base64.b64encode(sample_image_bytes).decode('utf-8')

@pytest.fixture
def sample_event_text():
    """Sample event text for testing."""
    return "Jazz Night at Paradiso, March 22, 2024, 21:00, €25"

# ============================================================================
# MOCKS
# ============================================================================

@pytest.fixture
def mock_queue_service():
    """Mock queue service."""
    mock = AsyncMock()
    mock.submit_extraction.return_value = "job_123"
    mock.get_job_status.return_value = {
        "status": "completed",
        "progress": 100,
        "created_at": datetime.now(),
        "result": {
            "event_id": "evt_123",
            "extracted": {"event_name": "Jazz Night"}
        }
    }
    mock.get_queue_stats.return_value = {"pending": 5}
    return mock

@pytest.fixture
def mock_extractor():
    """Mock unified extractor."""
    mock = AsyncMock()
    mock.extract.return_value = MagicMock(
        confidence=0.8,
        dict=lambda: {"event_name": "Jazz Night", "venue": "Paradiso"}
    )
    return mock

@pytest.fixture
def mock_validator():
    """Mock upload validator."""
    mock = AsyncMock()
    mock.validate_upload.return_value = {
        "content": "base64_content_here",
        "content_type": "image",
        "size_bytes": 1024,
        "dimensions": "100x100",
        "content_hash": "hash123"
    }
    return mock

# ============================================================================
# TEXT INGESTION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_text_ingestion_success(client, sample_event_text, mock_queue_service, mock_extractor, mock_validator):
    """Test successful text ingestion."""
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service), \
         patch('de_onderbuik_v4.api.routes.organizer.get_extractor', return_value=mock_extractor), \
         patch('de_onderbuik_v4.api.routes.organizer.get_validator', return_value=mock_validator):
        
        response = client.post(
            "/organizer/ingest",
            data={
                "text": sample_event_text,
                "extraction_mode": ExtractionMode.FULL.value,
                "priority": "normal",
                "session_id": "sess_123"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["job_id"] == "job_123"
        assert data["status"] == "queued"
        assert data["estimated_time_seconds"] == 60  # FULL mode
        assert data["queue_position"] == 5
        assert "preview" in data
        
        # Verify queue service was called
        mock_queue_service.submit_extraction.assert_called_once()

@pytest.mark.asyncio
async def test_text_ingestion_with_preview(client, sample_event_text, mock_queue_service, mock_extractor, mock_validator):
    """Test text ingestion generates preview."""
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service), \
         patch('de_onderbuik_v4.api.routes.organizer.get_extractor', return_value=mock_extractor), \
         patch('de_onderbuik_v4.api.routes.organizer.get_validator', return_value=mock_validator):
        
        response = client.post(
            "/organizer/ingest",
            data={
                "text": sample_event_text,
                "extraction_mode": ExtractionMode.PATTERN.value
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "preview" in data
        assert data["preview"]["event_name"] == "Jazz Night"
        assert data["estimated_time_seconds"] == 10  # PATTERN mode

# ============================================================================
# FILE UPLOAD TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_image_upload_success(client, sample_image_bytes, mock_queue_service, mock_extractor, mock_validator):
    """Test successful image upload."""
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service), \
         patch('de_onderbuik_v4.api.routes.organizer.get_extractor', return_value=mock_extractor), \
         patch('de_onderbuik_v4.api.routes.organizer.get_validator', return_value=mock_validator):
        
        response = client.post(
            "/organizer/ingest",
            files={"file": ("test_image.jpg", sample_image_bytes, "image/jpeg")},
            data={
                "extraction_mode": ExtractionMode.AUTO.value,
                "priority": "high",
                "organizer_id": "org_123"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["job_id"] == "job_123"
        assert data["status"] == "queued"
        assert data["estimated_time_seconds"] == 30  # AUTO mode
        
        # Verify validator was called
        mock_validator.validate_upload.assert_called_once()

@pytest.mark.asyncio
async def test_large_file_rejection(client, mock_queue_service, mock_extractor):
    """Test large file rejection."""
    from de_onderbuik_v4.api.middleware.upload_validator import ValidationError
    
    mock_validator = AsyncMock()
    mock_validator.validate_upload.side_effect = ValidationError("File too large")
    
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service), \
         patch('de_onderbuik_v4.api.routes.organizer.get_extractor', return_value=mock_extractor), \
         patch('de_onderbuik_v4.api.routes.organizer.get_validator', return_value=mock_validator):
        
        large_file = b"x" * (15 * 1024 * 1024)  # 15MB
        
        response = client.post(
            "/organizer/ingest",
            files={"file": ("large_image.jpg", large_file, "image/jpeg")},
            data={"extraction_mode": ExtractionMode.AUTO.value}
        )
        
        assert response.status_code == 400
        assert "File too large" in response.json()["detail"]

# ============================================================================
# VALIDATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_missing_content_error(client):
    """Test error when no content provided."""
    response = client.post(
        "/organizer/ingest",
        data={"extraction_mode": ExtractionMode.AUTO.value}
    )
    
    assert response.status_code == 400
    assert "Either file or text must be provided" in response.json()["detail"]

@pytest.mark.asyncio
async def test_both_file_and_text_error(client, sample_image_bytes):
    """Test error when both file and text provided."""
    response = client.post(
        "/organizer/ingest",
        files={"file": ("test.jpg", sample_image_bytes, "image/jpeg")},
        data={
            "text": "Some text",
            "extraction_mode": ExtractionMode.AUTO.value
        }
    )
    
    assert response.status_code == 400
    assert "Provide either file or text, not both" in response.json()["detail"]

@pytest.mark.asyncio
async def test_text_too_short_error(client):
    """Test error for text that's too short."""
    response = client.post(
        "/organizer/ingest",
        data={
            "text": "short",  # Less than 10 characters
            "extraction_mode": ExtractionMode.AUTO.value
        }
    )
    
    assert response.status_code == 400
    assert "Text too short" in response.json()["detail"]

# ============================================================================
# STATUS ENDPOINT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_job_status_success(client, mock_queue_service):
    """Test successful job status check."""
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service):
        
        response = client.get("/organizer/ingest/job_123/status")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["job_id"] == "job_123"
        assert data["status"] == "completed"
        assert data["progress"] == 100
        assert data["event_id"] == "evt_123"

@pytest.mark.asyncio
async def test_job_not_found_error(client):
    """Test job not found error."""
    mock_queue_service = AsyncMock()
    mock_queue_service.get_job_status.return_value = {"status": "not_found"}
    
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service):
        
        response = client.get("/organizer/ingest/nonexistent_job/status")
        
        assert response.status_code == 404
        assert "Job not found" in response.json()["detail"]

# ============================================================================
# BATCH INGESTION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_batch_ingestion_success(client, sample_event_text, mock_queue_service):
    """Test successful batch ingestion."""
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service):
        
        batch_data = [
            {
                "content_type": ContentType.TEXT.value,
                "content": sample_event_text,
                "extraction_mode": ExtractionMode.AUTO.value
            },
            {
                "content_type": ContentType.TEXT.value,
                "content": "Another event description",
                "extraction_mode": ExtractionMode.PATTERN.value
            }
        ]
        
        response = client.post("/organizer/ingest/batch", json=batch_data)
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_submitted"] == 2
        assert len(data["job_ids"]) == 2
        assert data["total_errors"] == 0

@pytest.mark.asyncio
async def test_batch_ingestion_partial_failure(client, sample_event_text):
    """Test batch ingestion with some failures."""
    mock_queue_service = AsyncMock()
    # First call succeeds, second fails
    mock_queue_service.submit_extraction.side_effect = ["job_123", Exception("Queue full")]
    
    with patch('de_onderbuik_v4.api.routes.organizer.get_queue_service', return_value=mock_queue_service):
        
        batch_data = [
            {
                "content_type": ContentType.TEXT.value,
                "content": sample_event_text,
                "extraction_mode": ExtractionMode.AUTO.value
            },
            {
                "content_type": ContentType.TEXT.value,
                "content": "Another event",
                "extraction_mode": ExtractionMode.AUTO.value
            }
        ]
        
        response = client.post("/organizer/ingest/batch", json=batch_data)
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_submitted"] == 1
        assert data["total_errors"] == 1
        assert len(data["errors"]) == 1
