"""
Test Suite for VisionProcessor Service

Purpose:
    Tests the business logic in VisionProcessor, specifically:
    - Image path handling (GCS, HTTP, local)
    - VisionAnalysisResult dataclass construction
    - Vision analysis orchestration behavior

Design Decisions:
    - Response parsing is tested in test_response_parser.py (avoid duplication)
    - Tests focus on VisionProcessor's orchestration responsibilities
    - Private method tests retained for path conversion (critical behavior)

These tests focus on pure business logic (no external API calls).
"""

import pytest

from apps.enrichment.enrichment.response_parser import ResponseParser
from apps.enrichment.services.vision_processor import (
    GCS_PUBLIC_URL_PREFIX,
    GCS_URI_PREFIX,
    VisionAnalysisResult,
    VisionProcessor,
)


class TestImagePathHandling:
    """Test image path conversion logic."""

    @pytest.fixture
    def mock_ingestor(self, mocker):
        """Create mock image ingestor."""
        return mocker.MagicMock()

    @pytest.fixture
    def response_parser(self):
        """Create response parser instance."""
        return ResponseParser()

    @pytest.fixture
    def processor(self, mock_ingestor, response_parser):
        """Create processor with mock ingestor and response parser."""
        return VisionProcessor(mock_ingestor, response_parser)

    def test_converts_gcs_uri_to_public_url(self, processor):
        """Should convert gs:// URIs to HTTPS public URLs."""
        gcs_uri = "gs://my-bucket/path/to/image.jpg"

        result = processor._get_accessible_image_path(gcs_uri)

        assert result == "https://storage.googleapis.com/my-bucket/path/to/image.jpg"
        assert not result.startswith(GCS_URI_PREFIX)
        assert result.startswith(GCS_PUBLIC_URL_PREFIX)

    def test_returns_http_urls_unchanged(self, processor):
        """Should return HTTP URLs unchanged."""
        http_url = "https://example.com/image.jpg"

        result = processor._get_accessible_image_path(http_url)

        assert result == http_url

    def test_returns_none_for_missing_local_file(self, processor, tmp_path):
        """Should return None for non-existent local files."""
        non_existent = str(tmp_path / "does_not_exist.jpg")

        result = processor._get_accessible_image_path(non_existent)

        assert result is None

    def test_returns_local_path_for_existing_file(self, processor, tmp_path):
        """Should return local path for existing files."""
        # Create a temporary file
        test_file = tmp_path / "test_image.jpg"
        test_file.write_bytes(b"fake image content")

        result = processor._get_accessible_image_path(str(test_file))

        assert result == str(test_file)


class TestVisionAnalysisResult:
    """Test VisionAnalysisResult dataclass."""

    def test_success_result_construction(self):
        """Should construct successful result."""
        vision_data = {"event": "Test", "entities": []}

        result = VisionAnalysisResult(
            success=True,
            vision_result=vision_data,
            processing_time=1.5,
        )

        assert result.success is True
        assert result.vision_result == vision_data
        assert result.processing_time == 1.5
        assert result.error is None

    def test_error_result_construction(self):
        """Should construct error result."""
        result = VisionAnalysisResult(
            success=False,
            error="Image file not found: /path/to/image.jpg",
        )

        assert result.success is False
        assert result.vision_result is None
        assert result.error == "Image file not found: /path/to/image.jpg"

    def test_default_values(self):
        """Should have correct default values."""
        result = VisionAnalysisResult(success=True)

        assert result.vision_result is None
        assert result.processing_time == 0.0
        assert result.error is None
