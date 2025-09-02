"""Tests for HTMX endpoints.

Tests dynamic interactions and partial rendering.
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from fastapi.testclient import TestClient
from fastapi import FastAPI
from de_onderbuik_v3.interfaces.web.routes import htmx
from de_onderbuik_v3.core.jobs import JobManager, JobStatus, Job
from datetime import datetime


@pytest.fixture
def app():
    """Create test FastAPI app."""
    app = FastAPI()
    app.include_router(htmx.router, prefix="/htmx")
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)


def test_upload_poster_success(client):
    """Test successful poster upload."""
    with patch.object(htmx.job_manager, 'create_job', new_callable=AsyncMock) as mock_create:
        mock_create.return_value = "test-job-123"
        
        # Create test file
        files = {'file': ('test.jpg', b'fake image data', 'image/jpeg')}
        
        response = client.post("/htmx/upload-poster", files=files)
        
        assert response.status_code == 200
        assert "test-job-123" in response.text
        assert "PROCESSING" in response.text


def test_upload_poster_invalid_file_type(client):
    """Test upload with invalid file type."""
    # Create test file with invalid type
    files = {'file': ('test.exe', b'fake exe data', 'application/x-msdownload')}
    
    response = client.post("/htmx/upload-poster", files=files)
    
    assert response.status_code == 200
    assert "ERROR" in response.text or "Invalid file type" in response.text


def test_check_job_status_processing(client):
    """Test checking status of processing job."""
    job = Job(
        id="test-job-123",
        type="poster_upload",
        status=JobStatus.PROCESSING,
        progress=50
    )
    
    with patch.object(htmx.job_manager, 'get_job', new_callable=AsyncMock) as mock_get:
        mock_get.return_value = job
        
        response = client.get("/htmx/job-status/test-job-123")
        
        assert response.status_code == 200
        assert "PROCESSING" in response.text
        assert "50%" in response.text


def test_check_job_status_complete(client):
    """Test checking status of completed job."""
    job = Job(
        id="test-job-123",
        type="poster_upload",
        status=JobStatus.COMPLETE,
        progress=100,
        result={
            "context": "Event extracted",
            "metadata": {
                "event_name": "Test Event",
                "city": "Amsterdam"
            },
            "processing_time_ms": 1000,
            "context_id": "ctx_123"
        }
    )
    
    with patch.object(htmx.job_manager, 'get_job', new_callable=AsyncMock) as mock_get:
        mock_get.return_value = job
        
        response = client.get("/htmx/job-status/test-job-123")
        
        assert response.status_code == 200
        assert "EVENT EXTRACTED" in response.text
        assert "Test Event" in response.text
        assert "Amsterdam" in response.text


def test_check_job_status_error(client):
    """Test checking status of failed job."""
    job = Job(
        id="test-job-123",
        type="poster_upload",
        status=JobStatus.ERROR,
        error="Processing failed"
    )
    
    with patch.object(htmx.job_manager, 'get_job', new_callable=AsyncMock) as mock_get:
        mock_get.return_value = job
        
        response = client.get("/htmx/job-status/test-job-123")
        
        assert response.status_code == 200
        assert "ERROR" in response.text
        assert "Processing failed" in response.text


def test_check_job_status_not_found(client):
    """Test checking status of non-existent job."""
    with patch.object(htmx.job_manager, 'get_job', new_callable=AsyncMock) as mock_get:
        mock_get.return_value = None
        
        response = client.get("/htmx/job-status/test-job-123")
        
        assert response.status_code == 200
        assert "Job not found" in response.text


def test_send_chat_message(client):
    """Test sending chat message."""
    with patch.object(htmx.job_manager, 'create_job', new_callable=AsyncMock) as mock_create:
        mock_create.return_value = "chat-job-123"
        
        response = client.post("/htmx/chat/send", data={
            "message": "Hello, bot!",
            "session_id": "session-123"
        })
        
        assert response.status_code == 200
        assert "Hello, bot!" in response.text
        assert "HX-Trigger" in response.headers


def test_search_suggestions(client):
    """Test search suggestions endpoint."""
    response = client.get("/htmx/search-suggestions", params={"query": "jazz"})
    
    assert response.status_code == 200
    assert "jazz" in response.text.lower()


def test_search_suggestions_short_query(client):
    """Test search suggestions with short query."""
    response = client.get("/htmx/search-suggestions", params={"query": "j"})
    
    assert response.status_code == 200
    assert response.text == ""  # No suggestions for short queries


def test_enrich_context(client):
    """Test context enrichment endpoint."""
    with patch.object(htmx.job_manager, 'create_job', new_callable=AsyncMock) as mock_create:
        mock_create.return_value = "enrich-job-123"
        
        response = client.post("/htmx/context/ctx_123/enrich")
        
        assert response.status_code == 200
        assert "PROCESSING" in response.text
        assert "enrich-job-123" in response.text


def test_get_modal_content_event(client):
    """Test getting modal content for event."""
    response = client.get("/htmx/modal/event/evt_001")
    
    assert response.status_code == 200
    assert "Event Details" in response.text


def test_get_modal_content_context(client):
    """Test getting modal content for context."""
    response = client.get("/htmx/modal/context/ctx_123")
    
    assert response.status_code == 200
    assert "Context Details" in response.text


def test_apply_filters(client):
    """Test applying search filters."""
    response = client.post("/htmx/filter/apply", data={
        "city": "Amsterdam",
        "event_type": "music",
        "price_max": "50"
    })
    
    assert response.status_code == 200
    assert "Amsterdam" in response.text


def test_cancel_job(client):
    """Test cancelling a job."""
    with patch.object(htmx.job_manager, 'cancel_job', new_callable=AsyncMock) as mock_cancel:
        mock_cancel.return_value = True
        
        response = client.delete("/htmx/job/test-job-123/cancel")
        
        assert response.status_code == 200
        assert "cancelled" in response.text.lower()


def test_cancel_job_not_found(client):
    """Test cancelling non-existent job."""
    with patch.object(htmx.job_manager, 'cancel_job', new_callable=AsyncMock) as mock_cancel:
        mock_cancel.return_value = False
        
        response = client.delete("/htmx/job/test-job-123/cancel")
        
        assert response.status_code == 404
        assert "not found" in response.text.lower()


def test_htmx_headers(client):
    """Test HTMX-specific headers are handled."""
    headers = {"HX-Request": "true", "HX-Trigger": "button-1"}
    
    response = client.get("/htmx/search-suggestions", 
                         params={"query": "test"},
                         headers=headers)
    
    assert response.status_code == 200
