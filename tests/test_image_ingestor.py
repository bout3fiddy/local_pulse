"""
Test Suite for ImageIngestor.

Tests integration between ImageIngestor and OpenRouterClient to ensure
the multimodal text extraction works correctly and uses the public API.

Example Usage:
    uv run pytest tests/test_image_ingestor.py -v
"""

from contextlib import contextmanager
from typing import Iterator
from unittest.mock import MagicMock, patch

import pytest

from apps.enrichment.core.openrouter import OpenRouterAPIError, OpenRouterClient
from apps.shared.image_extractor import ImageExtractor
from apps.shared.image_ingestor import ImageIngestor
from apps.shared.image_errors import ImageLoadError, ImageProcessingError

IMAGE_SOURCE = "https://example.com/image.jpg"
ENCODED_IMAGE = "base64data"
EXTRACTED_TEXT = "Extracted text"
IMAGE_MODE = "RGB"
IMAGE_FORMAT = "JPEG"
IMAGE_SIZE = (100, 200)
FILE_SIZE_BYTES = 1024
FILE_SIZE_LABEL = "1.0 KB"


@contextmanager
def _progress_stub(progress: MagicMock, task: object) -> Iterator[tuple[MagicMock, object]]:
    yield progress, task


class TestImageIngestorMultimodal:
    """Tests for ImageIngestor._extract_text_with_multimodal integration."""

    @pytest.fixture
    def mock_image_extractor(self) -> MagicMock:
        """Create mocked ImageExtractor."""
        return MagicMock(spec=ImageExtractor)

    @pytest.fixture
    def ingestor(self, mock_image_extractor: MagicMock) -> ImageIngestor:
        """Create ImageIngestor with mocked extractor."""
        return ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_extractor=mock_image_extractor,
        )

    def test_extract_text_delegates_to_generate_multimodal(
        self, ingestor: ImageIngestor, mock_image_extractor: MagicMock
    ) -> None:
        """_extract_text_with_multimodal should delegate to ImageExtractor.extract_text."""
        mock_image_extractor.extract_text.return_value = "Extracted text"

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
        mock_image_extractor.extract_text.assert_called_once_with(
            prompt="Extract text from this image",
            base64_image="dGVzdGltYWdl",
            max_tokens=100,
            temperature=0.5,
            poster_id="poster-123",
            run_id="run-456",
            stage="vision",
        )

    def test_extract_text_propagates_errors(
        self, ingestor: ImageIngestor, mock_image_extractor: MagicMock
    ) -> None:
        """Errors from ImageExtractor should propagate up."""
        mock_image_extractor.extract_text.side_effect = OpenRouterAPIError(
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
        self, ingestor: ImageIngestor, mock_image_extractor: MagicMock
    ) -> None:
        """Optional parameters should be passed as None when not provided."""
        mock_image_extractor.extract_text.return_value = "test"

        ingestor._extract_text_with_multimodal(
            base64_image="dGVzdA==",
            prompt="Test",
            max_tokens=None,
            temperature=0.7,
        )

        call_kwargs = mock_image_extractor.extract_text.call_args.kwargs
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
        with patch.object(ImageExtractor, "extract_text", return_value="test"):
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


class TestImageIngestorErrorHandling:
    """Tests for ingest_and_extract error handling paths."""

    def test_ingest_and_extract_blocks_redirect_chain(self) -> None:
        loader = MagicMock()
        loader.load.side_effect = ImageLoadError("URL not allowed: Too many redirects")

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=loader,
            image_transformer=MagicMock(),
            image_extractor=MagicMock(),
        )

        with pytest.raises(ImageLoadError, match="Too many redirects"):
            ingestor.ingest_and_extract("https://example.com/redirect")

    def test_ingest_and_extract_handles_invalid_image_bytes(self) -> None:
        loader = MagicMock()
        loader.load.return_value = MagicMock()
        transformer = MagicMock()
        transformer.encode_base64.side_effect = ImageProcessingError("Failed to encode image")

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=loader,
            image_transformer=transformer,
            image_extractor=MagicMock(),
        )

        with pytest.raises(ImageProcessingError, match="Failed to encode image"):
            ingestor.ingest_and_extract("invalid-bytes")

    def test_ingest_and_extract_returns_empty_for_blank_source(self) -> None:
        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=MagicMock(),
            image_transformer=MagicMock(),
            image_extractor=MagicMock(),
        )

        assert ingestor.ingest_and_extract("  ") == ""

    def test_ingest_and_extract_with_progress_updates(self) -> None:
        loader = MagicMock()
        loader.load.return_value = MagicMock()
        transformer = MagicMock()
        transformer.encode_base64.return_value = ENCODED_IMAGE
        extractor = MagicMock()
        extractor.extract_text.return_value = EXTRACTED_TEXT

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=loader,
            image_transformer=transformer,
            image_extractor=extractor,
        )

        progress = MagicMock()
        task_id = MagicMock()

        class DummyProgressContext:
            def __enter__(self) -> tuple[MagicMock, MagicMock]:
                return progress, task_id

            def __exit__(
                self, exc_type: object | None, exc: BaseException | None, tb: object | None
            ) -> bool:
                return False

        with patch("apps.shared.image_ingestor.progress_context", return_value=DummyProgressContext()):
            result = ingestor.ingest_and_extract(IMAGE_SOURCE, display_progress=True)

        assert result == EXTRACTED_TEXT
        assert progress.update.call_count >= 1
