"""
Test Suite for OrganizerAgentProcessor Service

Purpose:
    Tests the business logic in OrganizerAgentProcessor, specifically:
    - Image path handling (GCS, HTTP, local)
    - OrganizerAgentResult dataclass construction
    - Vision analysis orchestration behavior

Design Decisions:
    - Response parsing is tested in test_response_parser.py (avoid duplication)
    - Tests focus on OrganizerAgentProcessor's orchestration responsibilities
    - Private method tests retained for path conversion (critical behavior)

These tests focus on pure business logic (no external API calls).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.pipeline.enrichment.enrichment.response_parser import ResponseParseError, ResponseParser
from local_pulse.pipeline.enrichment.prompts.organizer_agent_prompt_template import ORGANIZER_AGENT_SCHEMA_VERSION
from local_pulse.pipeline.enrichment.services.organizer_agent_processor import (
    GCS_PUBLIC_URL_PREFIX,
    GCS_URI_PREFIX,
    OrganizerAgentResult,
    OrganizerAgentContext,
    OrganizerAgentProcessor,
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
        return OrganizerAgentProcessor(mock_ingestor, response_parser)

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


class TestOrganizerAgentResult:
    """Test OrganizerAgentResult dataclass."""

    def test_success_result_construction(self):
        """Should construct successful result."""
        vision_data = {"event": "Test", "entities": []}

        result = OrganizerAgentResult(
            success=True,
            vision_result=vision_data,
            processing_time=1.5,
        )

        assert result.success is True
        assert result.vision_result == vision_data
        assert result.processing_time == 1.5
        assert result.error is None


class TestOrganizerAgentProcessorAnalyze:
    """Tests for OrganizerAgentProcessor.analyze behavior."""

    @pytest.fixture
    def processor(self):
        mock_ingestor = MagicMock()
        response_parser = MagicMock()
        return OrganizerAgentProcessor(mock_ingestor, response_parser)

    @pytest.mark.asyncio
    async def test_analyze_handles_empty_response(self, processor):
        processor.response_parser.parse_organizer_agent_response.side_effect = ResponseParseError(
            "Empty response"
        )

        with (
            patch.object(processor, "_get_accessible_image_path", return_value="path.jpg"),
            patch(
                "local_pulse.pipeline.enrichment.services.organizer_agent_processor.asyncio.to_thread",
                new_callable=AsyncMock,
                return_value="",
            ),
        ):
            with pytest.raises(ResponseParseError):
                await processor.analyze("path.jpg", context_doc="")

    @pytest.mark.asyncio
    async def test_analyze_raises_on_invalid_json(self, processor):
        processor.response_parser.parse_organizer_agent_response.side_effect = ResponseParseError(
            "Invalid JSON"
        )

        with (
            patch.object(processor, "_get_accessible_image_path", return_value="path.jpg"),
            patch(
                "local_pulse.pipeline.enrichment.services.organizer_agent_processor.asyncio.to_thread",
                new_callable=AsyncMock,
                return_value="not-json",
            ),
        ):
            with pytest.raises(ResponseParseError):
                await processor.analyze("path.jpg", context_doc="")

    @pytest.mark.asyncio
    async def test_analyze_returns_expected_entities(self, processor):
        expected = {"entities": [{"name": "Artist"}], "events": []}
        processor.response_parser.parse_organizer_agent_response.return_value = expected

        with (
            patch.object(processor, "_get_accessible_image_path", return_value="path.jpg"),
            patch(
                "local_pulse.pipeline.enrichment.services.organizer_agent_processor.asyncio.to_thread",
                new_callable=AsyncMock,
                return_value="{\"entities\": []}",
            ),
        ):
            result = await processor.analyze("path.jpg", context_doc="")

        assert result.success is True
        assert result.vision_result is not None
        assert result.vision_result["entities"] == expected["entities"]
        assert result.vision_result["events"] == expected["events"]
        assert result.vision_result["schema_version"] == ORGANIZER_AGENT_SCHEMA_VERSION

    @pytest.mark.asyncio
    async def test_analyze_forwards_context_to_ingestion(self, processor):
        processor.response_parser.parse_organizer_agent_response.return_value = {"entities": [], "events": []}
        context = OrganizerAgentContext(
            location_hint="Amsterdam",
            extra_context="Late-night techno",
            existing_event_types=("concert",),
            max_tokens=1234,
            poster_id="poster-1",
            run_id="run-1",
            stage="stage-2",
        )

        with (
            patch.object(processor, "_get_accessible_image_path", return_value="path.jpg"),
            patch(
                "local_pulse.pipeline.enrichment.services.organizer_agent_processor.asyncio.to_thread",
                new_callable=AsyncMock,
                return_value="{\"entities\": [], \"events\": []}",
            ) as to_thread_mock,
        ):
            await processor.analyze("path.jpg", context_doc="ctx", context=context)

        to_thread_mock.assert_awaited_once()
        # _run_ingestion now builds an ImageIngestionRequest and passes it as a
        # positional arg: asyncio.to_thread(ingestor.ingest, request, display_progress=False)
        request = to_thread_mock.await_args.args[1]
        assert request.max_tokens == 1234
        assert request.poster_id == "poster-1"
        assert request.run_id == "run-1"
        assert request.stage == "stage-2"

    def test_error_result_construction(self):
        """Should construct error result."""
        result = OrganizerAgentResult(
            success=False,
            error="Image file not found: /path/to/image.jpg",
        )

        assert result.success is False
        assert result.vision_result is None
        assert result.error == "Image file not found: /path/to/image.jpg"

    def test_default_values(self):
        """Should have correct default values."""
        result = OrganizerAgentResult(success=True)

        assert result.vision_result is None
        assert result.processing_time == 0.0
        assert result.error is None
