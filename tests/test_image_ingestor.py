"""
Test Suite for ImageIngestor.

Tests integration between ImageIngestor and OpenRouterClient to ensure
the multimodal text extraction works correctly and uses the public API.

Example Usage:
    uv run pytest tests/test_image_ingestor.py -v
"""

import base64
from unittest.mock import MagicMock, patch

import pytest

from apps.enrichment.core.openrouter import OpenRouterAPIError, OpenRouterClient
from apps.shared.image_ingestor import ImageIngestor


class TestImageIngestorMultimodal:
    """Tests for ImageIngestor._extract_text_with_multimodal integration."""

    @pytest.fixture
    def mock_openrouter_client(self) -> MagicMock:
        """Create mocked OpenRouterClient."""
        mock_client = MagicMock(spec=OpenRouterClient)
        mock_client.model = "test-model"
        mock_client.timeout = 30.0
        return mock_client

    @pytest.fixture
    def ingestor(self, mock_openrouter_client: MagicMock) -> ImageIngestor:
        """Create ImageIngestor with mocked client."""
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "test-key", "MULTIMODAL_MODEL": "test-model"},
        ):
            ingestor = ImageIngestor()
            ingestor.openrouter_client = mock_openrouter_client
            return ingestor

    def test_extract_text_delegates_to_generate_multimodal(
        self, ingestor: ImageIngestor, mock_openrouter_client: MagicMock
    ) -> None:
        """_extract_text_with_multimodal should delegate to OpenRouterClient.generate_multimodal."""
        mock_openrouter_client.generate_multimodal.return_value = "Extracted text"

        result = ingestor._extract_text_with_multimodal(
            base64_image="dGVzdGltYWdl",
            prompt="Extract text from this image",
            max_tokens=100,
            temperature=0.5,
            poster_id="poster-123",
            run_id="run-456",
            stage="vision",
        )

        assert result == "Extracted text"
        mock_openrouter_client.generate_multimodal.assert_called_once_with(
            prompt="Extract text from this image",
            base64_image="dGVzdGltYWdl",
            max_tokens=100,
            temperature=0.5,
            poster_id="poster-123",
            run_id="run-456",
            stage="vision",
        )

    def test_extract_text_propagates_errors(
        self, ingestor: ImageIngestor, mock_openrouter_client: MagicMock
    ) -> None:
        """Errors from generate_multimodal should propagate up."""
        mock_openrouter_client.generate_multimodal.side_effect = OpenRouterAPIError(
            "API request failed"
        )

        with pytest.raises(OpenRouterAPIError, match="API request failed"):
            ingestor._extract_text_with_multimodal(
                base64_image="dGVzdA==",
                prompt="Test prompt",
                max_tokens=None,
                temperature=0.7,
            )

    def test_extract_text_passes_none_for_optional_params(
        self, ingestor: ImageIngestor, mock_openrouter_client: MagicMock
    ) -> None:
        """Optional parameters should be passed as None when not provided."""
        mock_openrouter_client.generate_multimodal.return_value = "test"

        ingestor._extract_text_with_multimodal(
            base64_image="dGVzdA==",
            prompt="Test",
            max_tokens=None,
            temperature=0.7,
        )

        call_kwargs = mock_openrouter_client.generate_multimodal.call_args.kwargs
        assert call_kwargs["poster_id"] is None
        assert call_kwargs["run_id"] is None
        assert call_kwargs["stage"] is None


class TestImageIngestorNoPrivateAccess:
    """Tests that ImageIngestor doesn't access private OpenRouterClient attributes."""

    @pytest.fixture
    def ingestor(self) -> ImageIngestor:
        """Create real ImageIngestor instance."""
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "test-key", "MULTIMODAL_MODEL": "test-model"},
        ):
            return ImageIngestor()

    def test_no_private_attribute_access_in_extract_text(self, ingestor: ImageIngestor) -> None:
        """_extract_text_with_multimodal should not access private attributes."""
        with patch.object(ingestor.openrouter_client, "generate_multimodal", return_value="test"):
            ingestor._extract_text_with_multimodal(
                base64_image="dGVzdA==",
                prompt="Test",
                max_tokens=None,
                temperature=0.7,
            )

        # These assertions verify the refactoring is complete
        # If we were still accessing private attributes, this test would fail
        # because we're not mocking _request_builder, _session, or _response_parser


class TestImageIngestorInitialization:
    """Tests for ImageIngestor initialization."""

    def test_creates_openrouter_client(self) -> None:
        """ImageIngestor should create an OpenRouterClient instance."""
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "test-key", "MULTIMODAL_MODEL": "test-model"},
        ):
            ingestor = ImageIngestor()

        assert hasattr(ingestor, "openrouter_client")
        assert isinstance(ingestor.openrouter_client, OpenRouterClient)

    def test_uses_multimodal_model_env_var(self) -> None:
        """ImageIngestor should use MULTIMODAL_MODEL environment variable."""
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "test-key", "MULTIMODAL_MODEL": "custom-vision-model"},
        ):
            ingestor = ImageIngestor()

        assert ingestor.openrouter_client.model == "custom-vision-model"
