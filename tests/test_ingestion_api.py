"""
FastAPI endpoint tests for Ingestion API.

Tests the /upload and /health endpoints with proper authentication and error handling.
"""

import json
import os
import pytest
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock, patch

from apps.ingestion.main import app


@pytest.fixture
def client(mock_db_pool):
    """Create FastAPI test client with mocked dependencies."""
    from apps.ingestion.api.dependencies import get_db_pool
    
    # Override database pool dependency
    app.dependency_overrides[get_db_pool] = lambda: mock_db_pool
    
    yield TestClient(app)
    
    # Clean up
    app.dependency_overrides.clear()


@pytest.fixture
def mock_db_pool():
    """Create a mock database pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=1)  # For health check
    conn.fetch = AsyncMock(return_value=[])
    conn.execute = AsyncMock()
    
    acquire = AsyncMock()
    acquire.__aenter__ = AsyncMock(return_value=conn)
    acquire.__aexit__ = AsyncMock(return_value=None)
    pool.acquire = MagicMock(return_value=acquire)
    
    return pool


@pytest.fixture
def sample_image_file(tmp_path):
    """Create a sample image file for testing."""
    image_path = tmp_path / "test_poster.jpg"
    # Create a minimal valid JPEG header
    image_path.write_bytes(
        b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00'
        b'\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t'
        b'\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a'
        b'\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<'
        b'\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x01\x01\x11\x00\x02\x11\x01'
        b'\x03\x11\x01\xff\xc4\x00\x14\x00\x01\x00\x00\x00\x00\x00\x00\x00'
        b'\x00\x00\x00\x00\x00\x00\x00\x00\x08\xff\xc4\x00\x14\x10\x01\x00'
        b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xff'
        b'\xda\x00\x08\x01\x01\x00\x00?\x00\xff\xd9'
    )
    return image_path


def test_health_endpoint(client):
    """Test health check endpoint."""
    response = client.get("/api/v1/health")
    
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "version" in data
    assert "database_connected" in data


def test_upload_missing_authorization(client, sample_image_file):
    """Test that upload requires authorization."""
    from apps.ingestion.api.dependencies import verify_upload_token
    
    # Override to raise 401
    def raise_401():
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    
    app.dependency_overrides[verify_upload_token] = raise_401
    
    try:
        with open(sample_image_file, "rb") as f:
            response = client.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", f, "image/jpeg")}
            )
        
        assert response.status_code == 401
        assert "authorization" in response.json()["detail"].lower() or "missing" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)


def test_upload_invalid_file_type(client):
    """Test that upload rejects non-image files."""
    from apps.ingestion.api.dependencies import verify_upload_token
    app.dependency_overrides[verify_upload_token] = lambda: "test@example.com"
    
    try:
        response = client.post(
            "/api/v1/upload",
            files={"file": ("test.txt", b"not an image", "text/plain")}
        )
        
        assert response.status_code == 400
        assert "image" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)


def test_upload_invalid_json_urls(client, sample_image_file):
    """Test that upload validates JSON format for user_provided_urls."""
    from apps.ingestion.api.dependencies import verify_upload_token
    app.dependency_overrides[verify_upload_token] = lambda: "test@example.com"
    
    try:
        with open(sample_image_file, "rb") as f:
            response = client.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", f, "image/jpeg")},
                data={"user_provided_urls": "not valid json"}
            )
        
        assert response.status_code == 400
        assert "json" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)


def test_upload_invalid_url_format(client, sample_image_file):
    """Test that upload validates URL format."""
    from apps.ingestion.api.dependencies import verify_upload_token
    app.dependency_overrides[verify_upload_token] = lambda: "test@example.com"
    
    try:
        with open(sample_image_file, "rb") as f:
            response = client.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", f, "image/jpeg")},
                data={"user_provided_urls": json.dumps(["not-a-url"])}
            )
        
        assert response.status_code == 400
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)


def test_upload_success_mock(client, sample_image_file):
    """Test successful upload with mocked dependencies."""
    from apps.ingestion.api.dependencies import verify_upload_token, get_combined_processor
    from apps.ingestion.core.combined_processor import ProcessingResult
    
    mock_processor = MagicMock()
    mock_result = ProcessingResult(
        accepted=True,
        poster_id="test-poster-id-123",
        processing_time=0.5,
        qr_url=None
    )
    # Use a sync wrapper for TestClient compatibility
    async def async_process_image(*args, **kwargs):
        return mock_result
    
    mock_processor.process_image = async_process_image
    
    app.dependency_overrides[verify_upload_token] = lambda: "test@example.com"
    app.dependency_overrides[get_combined_processor] = lambda: mock_processor
    
    try:
        with open(sample_image_file, "rb") as f:
            response = client.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", f, "image/jpeg")},
                data={
                    "user_provided_urls": json.dumps(["https://venue.nl/event"]),
                    "location_hint": "Utrecht",
                    "uploaded_by": "test@example.com"
                }
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["accepted"] is True
        assert data["poster_id"] == "test-poster-id-123"
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)
        app.dependency_overrides.pop(get_combined_processor, None)


def test_upload_duplicate_detection(client, sample_image_file):
    """Test upload with duplicate detection."""
    from apps.ingestion.api.dependencies import verify_upload_token, get_combined_processor
    from apps.ingestion.core.combined_processor import ProcessingResult
    
    mock_processor = MagicMock()
    mock_result = ProcessingResult(
        accepted=False,
        is_duplicate=True,
        duplicate_poster_id="existing-poster-id",
        existing_event_url="https://www.localpulse.nl/event/existing-poster-id/",
        sscd_similarity=0.95,
        rejection_reason="Duplicate poster (similarity: 95.0%)",
        processing_time=0.3
    )
    mock_processor.process_image = AsyncMock(return_value=mock_result)
    
    app.dependency_overrides[verify_upload_token] = lambda: "test@example.com"
    app.dependency_overrides[get_combined_processor] = lambda: mock_processor
    
    try:
        with open(sample_image_file, "rb") as f:
            response = client.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", f, "image/jpeg")}
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["accepted"] is False
        assert data["is_duplicate"] is True
        assert data["existing_event_url"] is not None
        assert data["sscd_similarity"] == 0.95
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)
        app.dependency_overrides.pop(get_combined_processor, None)


def test_upload_with_metadata(client, sample_image_file):
    """Test upload with all metadata fields."""
    from apps.ingestion.api.dependencies import verify_upload_token, get_combined_processor
    from apps.ingestion.core.combined_processor import ProcessingResult
    
    call_metadata = {}
    
    mock_processor = MagicMock()
    mock_result = ProcessingResult(
        accepted=True,
        poster_id="test-poster-id-456",
        processing_time=0.6
    )
    
    async def async_process_image(*args, **kwargs):
        call_metadata.update(kwargs.get('metadata', {}))
        return mock_result
    
    mock_processor.process_image = async_process_image
    
    app.dependency_overrides[verify_upload_token] = lambda: "test@example.com"
    app.dependency_overrides[get_combined_processor] = lambda: mock_processor
    
    try:
        with open(sample_image_file, "rb") as f:
            response = client.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", f, "image/jpeg")},
                data={
                    "user_provided_urls": json.dumps(["https://venue.nl/event", "https://tickets.nl/event"]),
                    "location_hint": "Utrecht, Netherlands",
                    "extra_context": "Free entry before 11pm",
                    "ticketing_url": "https://tickets.nl/event"
                }
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["accepted"] is True
        
        # Verify processor was called with correct metadata
        assert call_metadata["user_provided_urls"] == ["https://venue.nl/event", "https://tickets.nl/event"]
        assert call_metadata["location_hint"] == "Utrecht, Netherlands"
        assert call_metadata["extra_context"] == "Free entry before 11pm"
        assert call_metadata["ticketing_url"] == "https://tickets.nl/event"
        assert call_metadata["uploaded_by"] == "test@example.com"
    finally:
        app.dependency_overrides.pop(verify_upload_token, None)
        app.dependency_overrides.pop(get_combined_processor, None)

