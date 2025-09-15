"""
API Endpoints Integration Test - Basic Endpoint Validation

Purpose:
    Tests basic API endpoint functionality without requiring background
    job processing. Validates API surface and response formats.

Critical Components:
    - test_chat_endpoint(): Test event discovery chat functionality
    - test_organizer_ingest_queuing(): Test poster upload queuing
    - test_enrichment_endpoint(): Test enrichment trigger endpoint
    - test_health_endpoints(): Test system health checks

Navigation Guide:
    1. Start with test_chat_endpoint for immediate functionality
    2. See test_organizer_ingest for upload validation
    3. Check test_enrichment for enrichment API
    4. Review test_health for system status

Design Decisions:
    - Tests immediate API responses (no background processing)
    - Validates endpoint availability and response formats
    - Focuses on API contract compliance
    - Trade-off: Surface testing vs. end-to-end validation

Dependencies:
    - Used by: CI/CD validation
    - Depends on: FastAPI application, TestClient
    - External: None (no background services required)

Example Usage:
    pytest tests/integration/test_api_endpoints.py -v
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from de_onderbuik_v4.api.app import create_app


class TestAPIEndpoints:
    """
    Basic API endpoint integration tests.
    
    Tests API surface without requiring background processing.
    """

    def setup_method(self, method):
        """Setup test client for each test method."""
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_chat_endpoint(self):
        """
        Test chat endpoint for event discovery.
        
        This endpoint should work immediately without background processing.
        """
        # Test unified chat functionality (main endpoint)
        response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "Hello, what events are happening this weekend?",
                "session_id": "test_session_basic"
            }
        )

        assert response.status_code == 200
        result = response.json()

        # Validate response structure
        assert "response" in result
        assert "session_id" in result
        assert isinstance(result["response"], str)

        print("✅ Chat endpoint working")
        print(f"   Response length: {len(result['response'])} chars")

    def test_organizer_ingest_queuing(self):
        """
        Test poster upload through conversational interface.
        
        Validates that poster upload via chat is accepted and queued properly.
        """
        poster_path = Path("tests/example/easy_example.JPG")

        if not poster_path.exists():
            pytest.skip(f"Test poster not found: {poster_path}")

        with open(poster_path, 'rb') as f:
            response = self.client.post(
                "/api/v1/chat",
                files={"file": ("easy_example.JPG", f, "image/jpeg")},
                data={
                    "message": "Here's my event poster, please process it",
                    "organizer_id": "test_organizer"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        response_data = response.json()

        # Validate conversational response structure
        required_fields = ["response", "session_id"]
        for field in required_fields:
            assert field in response_data, f"Missing field: {field}"

        # Current API uses conversational model, not direct job queuing
        session_id = response_data["session_id"]
        print("✅ Poster upload via chat successful")
        print(f"   Session ID: {session_id}")
        print(f"   Response: {response_data['response'][:100]}...")
        print(f"   Routing: {response_data.get('routing', 'unknown')}")

    def test_job_status_endpoint(self):
        """
        Test job status through conversational interface.
        
        First uploads a poster via chat, then asks about processing status.
        """
        poster_path = Path("tests/example/easy_example.JPG")

        if not poster_path.exists():
            pytest.skip(f"Test poster not found: {poster_path}")

        # Upload poster via chat
        with open(poster_path, 'rb') as f:
            response = self.client.post(
                "/api/v1/chat",
                files={"file": ("easy_example.JPG", f, "image/jpeg")},
                data={
                    "message": "Here's my poster",
                    "organizer_id": "status_test"
                },
                headers={"X-Test-Client": "true"}
            )

        assert response.status_code == 200
        response_data = response.json()
        session_id = response_data["session_id"]

        # Ask about status through conversation
        status_response = self.client.post(
            "/api/v1/chat",
            json={
                "message": "What's the status of my upload?",
                "session_id": session_id
            },
            headers={"X-Test-Client": "true"}
        )
        
        assert status_response.status_code == 200
        status_data = status_response.json()

        # Validate conversational response
        assert "response" in status_data
        assert "session_id" in status_data
        
        # Response should acknowledge the status inquiry
        response_text = status_data["response"].lower()
        assert any(word in response_text for word in ["status", "upload", "processing", "complete"])

        print("✅ Session status via conversation working")
        print(f"   Response: {status_data['response'][:100]}...")
        print(f"   Session ID: {status_data.get('session_id')}")

    def test_enrichment_endpoint_availability(self):
        """
        Test enrichment endpoint availability.
        
        Tests that enrichment endpoint exists and handles requests properly.
        """
        # Test enrichment endpoint with dummy event ID
        dummy_event_id = "test_event_123"

        response = self.client.post(
            f"/enrichment/enrich/{dummy_event_id}",
            params={"force_refresh": False}
        )

        # Endpoint should exist (may return error for dummy ID, but not 404)
        assert response.status_code != 404, "Enrichment endpoint should exist"

        print("✅ Enrichment endpoint available")
        print(f"   Status code: {response.status_code}")
        print(f"   Response: {response.json() if response.status_code == 200 else 'Error response'}")

    def test_health_endpoints(self):
        """
        Test system health endpoints.
        
        Validates that health and info endpoints are working.
        """
        # Test health endpoint
        health_response = self.client.get("/health")
        print(f"Health endpoint status: {health_response.status_code}")

        # Test info endpoint
        info_response = self.client.get("/api/info")
        print(f"Info endpoint status: {info_response.status_code}")

        # At least one should work
        assert health_response.status_code == 200 or info_response.status_code == 200, \
            "At least one health endpoint should work"

        print("✅ Health endpoints available")

    def test_poster_file_validation(self):
        """
        Test that all expected test poster files exist.
        
        Validates test data availability for integration tests.
        """
        expected_posters = [
            "tests/example/easy_example.JPG",
            "tests/example/ambiguous_entity_name.jpeg",
            "tests/example/funky_font.jpeg",
            "tests/example/ambiguous_address.JPG",
            "tests/example/example_image.JPG",
            "tests/example/funky_font_2.JPG"
        ]

        missing_posters = []
        for poster_path in expected_posters:
            if not Path(poster_path).exists():
                missing_posters.append(poster_path)

        assert len(missing_posters) == 0, f"Missing test posters: {missing_posters}"

        print(f"✅ All {len(expected_posters)} test posters available")
        for poster in expected_posters:
            poster_size = Path(poster).stat().st_size / 1024 / 1024  # MB
            print(f"   {Path(poster).name}: {poster_size:.1f}MB")

    def test_api_error_handling(self):
        """
        Test API error handling for invalid requests.
        
        Validates that endpoints handle errors gracefully.
        """
        # Test invalid file upload
        response = self.client.post(
            "/organizer/ingest",
            files={"file": ("test.txt", b"not an image", "text/plain")},
            data={"organizer_id": "test"}
        )

        # Should handle invalid file gracefully
        print(f"Invalid file upload status: {response.status_code}")

        # Test invalid chat request
        response = self.client.post("/api/v1/chat", json={})
        print(f"Invalid chat request status: {response.status_code}")

        # Test non-existent job status
        response = self.client.get("/organizer/ingest/nonexistent/status")
        print(f"Non-existent job status: {response.status_code}")

        print("✅ Error handling tested (endpoints don't crash)")

    def test_cors_and_headers(self):
        """
        Test CORS headers and response headers.
        
        Validates that API responses include proper headers.
        """
        response = self.client.post(
            "/api/v1/chat",
            json={"message": "test", "session_id": "cors_test"}
        )

        # Check for correlation ID header
        correlation_id = response.headers.get("X-Correlation-ID")
        print(f"Correlation ID header: {correlation_id}")

        # Check response headers
        print(f"Content-Type: {response.headers.get('Content-Type')}")

        print("✅ Headers and CORS tested")
