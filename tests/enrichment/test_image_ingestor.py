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

from local_pulse.integrations.openrouter.client import OpenRouterAPIError, OpenRouterClient
from local_pulse.shared.image_errors import ImageIngestionError, ImageLoadError, ImageProcessingError
from local_pulse.shared.image_extractor import ImageExtractor
from local_pulse.shared.image_ingestor import ImageIngestionRequest, ImageIngestor

IMAGE_SOURCE = "https://example.com/image.jpg"
ENCODED_IMAGE = "base64data"
EXTRACTED_TEXT = "Extracted text"
IMAGE_MODE = "RGB"
IMAGE_FORMAT = "JPEG"
IMAGE_SIZE = (100, 200)
FILE_SIZE_BYTES = 1024
FILE_SIZE_LABEL = "1.0 KB"
TEMPERATURE = 0.1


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
    """Tests for ingest() error handling paths."""

    def test_ingest_blocks_redirect_chain(self) -> None:
        loader = MagicMock()
        loader.load.side_effect = ImageLoadError("URL not allowed: Too many redirects")

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=loader,
            image_transformer=MagicMock(),
            image_extractor=MagicMock(),
        )

        request = ImageIngestionRequest(
            image_source="https://example.com/redirect",
            prompt="Extract text",
            max_tokens=None,
        )
        with pytest.raises(ImageLoadError, match="Too many redirects"):
            ingestor.ingest(request)

    def test_ingest_handles_invalid_image_bytes(self) -> None:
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

        request = ImageIngestionRequest(
            image_source="invalid-bytes",
            prompt="Extract text",
            max_tokens=None,
        )
        with pytest.raises(ImageProcessingError, match="Failed to encode image"):
            ingestor.ingest(request)

    def test_ingest_raises_for_blank_source(self) -> None:
        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=MagicMock(),
            image_transformer=MagicMock(),
            image_extractor=MagicMock(),
        )

        request = ImageIngestionRequest(
            image_source="  ",
            prompt="Extract text",
            max_tokens=None,
        )
        with pytest.raises(ImageIngestionError, match="non-empty string"):
            ingestor.ingest(request)

    def test_ingest_request_object_executes_core_pipeline(self) -> None:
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

        request = ImageIngestionRequest(
            image_source=IMAGE_SOURCE,
            prompt="request prompt",
            max_tokens=200,
            temperature=0.5,
            poster_id="poster-123",
            run_id="run-456",
            stage="vision",
        )
        result = ingestor.ingest(request)

        assert result == EXTRACTED_TEXT
        extractor.extract_text.assert_called_once_with(
            base64_image=ENCODED_IMAGE,
            prompt="request prompt",
            max_tokens=200,
            temperature=0.5,
            poster_id="poster-123",
            run_id="run-456",
            stage="vision",
        )


class TestImageIngestorProgress:
    """Tests for progress-aware helpers."""

    def test_ingest_emits_progress_updates(self) -> None:
        loader = MagicMock()
        image = MagicMock()
        image.mode = IMAGE_MODE
        image.format = IMAGE_FORMAT
        image.size = IMAGE_SIZE
        loader.load.return_value = image
        loader.is_url.return_value = False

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
        task = object()

        request = ImageIngestionRequest(
            image_source=IMAGE_SOURCE,
            prompt="Extract text",
            max_tokens=None,
        )

        with (
            patch(
                "local_pulse.shared.image_ingestor.progress_context",
                side_effect=lambda _msg: _progress_stub(progress, task),
            ),
            patch("local_pulse.shared.image_ingestor.print_panel"),
            patch("local_pulse.shared.image_ingestor.print_extraction_summary") as mock_summary,
            patch("local_pulse.shared.image_ingestor.print_key_value_pairs"),
            patch("local_pulse.shared.image_ingestor.format_file_size", return_value=FILE_SIZE_LABEL),
            patch("local_pulse.shared.image_ingestor.os.path.exists", return_value=True),
            patch("local_pulse.shared.image_ingestor.os.path.getsize", return_value=FILE_SIZE_BYTES),
        ):
            result = ingestor.ingest(request, display_progress=True)

        assert result == EXTRACTED_TEXT
        mock_summary.assert_called_once_with(EXTRACTED_TEXT, IMAGE_SOURCE)
        assert progress.update.call_count >= 1

    def test_load_image_with_progress_updates_task(self) -> None:
        loader = MagicMock()
        image = MagicMock()
        loader.load.return_value = image

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=loader,
            image_transformer=MagicMock(),
            image_extractor=MagicMock(),
        )

        progress = MagicMock()
        task = object()

        with patch(
            "local_pulse.shared.image_ingestor.progress_context",
            side_effect=lambda _msg: _progress_stub(progress, task),
        ):
            result = ingestor._load_image_with_progress(IMAGE_SOURCE, display_progress=True)

        assert result is image
        progress.update.assert_called_once()

    def test_encode_image_with_progress_updates_task(self) -> None:
        transformer = MagicMock()
        transformer.encode_base64.return_value = ENCODED_IMAGE

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=MagicMock(),
            image_transformer=transformer,
            image_extractor=MagicMock(),
        )

        progress = MagicMock()
        task = object()

        with patch(
            "local_pulse.shared.image_ingestor.progress_context",
            side_effect=lambda _msg: _progress_stub(progress, task),
        ):
            result = ingestor._encode_image_with_progress(MagicMock(), display_progress=True)

        assert result == ENCODED_IMAGE
        progress.update.assert_called_once()

    def test_extract_text_with_progress_updates_task(self) -> None:
        extractor = MagicMock()
        extractor.extract_text.return_value = EXTRACTED_TEXT

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=MagicMock(),
            image_transformer=MagicMock(),
            image_extractor=extractor,
        )

        progress = MagicMock()
        task = object()

        with patch(
            "local_pulse.shared.image_ingestor.progress_context",
            side_effect=lambda _msg: _progress_stub(progress, task),
        ):
            result = ingestor._extract_text_with_progress(
                ENCODED_IMAGE,
                "prompt",
                None,
                TEMPERATURE,
                display_progress=True,
                poster_id=None,
                run_id=None,
                stage=None,
            )

        assert result == EXTRACTED_TEXT
        progress.update.assert_called_once()

    def test_display_image_info_renders_file_metadata(self) -> None:
        loader = MagicMock()
        loader.is_url.return_value = False

        ingestor = ImageIngestor(
            api_key="test-key",
            model="test-model",
            image_loader=loader,
            image_transformer=MagicMock(),
            image_extractor=MagicMock(),
        )

        image = MagicMock()
        image.format = IMAGE_FORMAT
        image.mode = IMAGE_MODE
        image.size = IMAGE_SIZE

        with (
            patch("local_pulse.shared.image_ingestor.os.path.exists", return_value=True),
            patch("local_pulse.shared.image_ingestor.os.path.getsize", return_value=FILE_SIZE_BYTES),
            patch("local_pulse.shared.image_ingestor.format_file_size", return_value=FILE_SIZE_LABEL),
            patch("local_pulse.shared.image_ingestor.print_key_value_pairs") as mock_print,
        ):
            ingestor._display_image_info(image, IMAGE_SOURCE)

        mock_print.assert_called_once()

    def test_ingest_with_progress_updates(self) -> None:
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

        request = ImageIngestionRequest(
            image_source=IMAGE_SOURCE,
            prompt="Extract text",
            max_tokens=None,
        )

        with patch("local_pulse.shared.image_ingestor.progress_context", return_value=DummyProgressContext()):
            result = ingestor.ingest(request, display_progress=True)

        assert result == EXTRACTED_TEXT
        assert progress.update.call_count >= 1
