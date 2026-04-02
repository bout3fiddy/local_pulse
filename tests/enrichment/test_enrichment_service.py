"""
Test Suite for EnrichmentService.

Tests the refactored EnrichmentService that orchestrates the multi-stage
enrichment pipeline. Focus on business logic: stage orchestration, error
handling, and result aggregation.

Example Usage:
    uv run pytest tests/test_enrichment_service.py -v
"""

from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.pipeline.enrichment.services.enrichment_service import (
    EnrichmentService,
    PipelineResult,
    PipelineStage,
    StageResult,
)


@dataclass
class MockProcessorResult:
    """Mock result from a processor."""

    success: bool
    processing_time: float = 1.0
    error: str | None = None
    entities_enriched: int = 0


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Mock database connection pool."""
    pool = MagicMock()
    conn = AsyncMock()
    conn.execute = AsyncMock()

    class AcquireContextManager:
        async def __aenter__(self) -> AsyncMock:
            return conn

        async def __aexit__(self, *args: Any) -> None:
            pass

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


@pytest.fixture
def mock_config() -> MagicMock:
    """Mock configuration object."""
    return MagicMock()


@pytest.fixture
def enrichment_service(mock_db_pool: MagicMock, mock_config: MagicMock) -> EnrichmentService:
    """Create EnrichmentService with mocked dependencies."""
    return EnrichmentService(db_pool=mock_db_pool, config=mock_config)


class TestPipelineResult:
    """Tests for PipelineResult dataclass."""

    def test_total_time_calculation(self) -> None:
        """Total time should sum all stage times."""
        result = PipelineResult(poster_id="test-123", success=True)
        result.stage_results[PipelineStage.ORGANIZER_AGENT_ANALYSIS] = StageResult(
            stage=PipelineStage.ORGANIZER_AGENT_ANALYSIS,
            success=True,
            processing_time=2.5,
        )
        result.stage_results[PipelineStage.ENTITY_ENRICHMENT] = StageResult(
            stage=PipelineStage.ENTITY_ENRICHMENT,
            success=True,
            processing_time=3.5,
        )

        assert result.total_time == 6.0

    def test_total_time_empty_stages(self) -> None:
        """Total time should be 0 for no stages."""
        result = PipelineResult(poster_id="test-123", success=False)

        assert result.total_time == 0.0

    def test_to_dict_success(self) -> None:
        """to_dict should include all timing info on success."""
        result = PipelineResult(poster_id="test-123", success=True)
        result.stage_results[PipelineStage.ORGANIZER_AGENT_ANALYSIS] = StageResult(
            stage=PipelineStage.ORGANIZER_AGENT_ANALYSIS,
            success=True,
            processing_time=1.5,
        )
        result.stage_results[PipelineStage.ENTITY_ENRICHMENT] = StageResult(
            stage=PipelineStage.ENTITY_ENRICHMENT,
            success=True,
            processing_time=2.0,
            metadata={"entities_enriched": 5},
        )
        result.stage_results[PipelineStage.COPYWRITING] = StageResult(
            stage=PipelineStage.COPYWRITING,
            success=True,
            processing_time=0.5,
        )

        d = result.to_dict()

        assert d["poster_id"] == "test-123"
        assert d["success"] is True
        assert d["vision_time"] == 1.5
        assert d["enrichment_time"] == 2.0
        assert d["entities_enriched"] == 5
        assert d["copywriting_time"] == 0.5
        assert "error" not in d

    def test_to_dict_with_error(self) -> None:
        """to_dict should include error and failed stage."""
        result = PipelineResult(
            poster_id="test-123",
            success=False,
            final_error="Vision analysis failed",
        )
        result.stage_results[PipelineStage.ORGANIZER_AGENT_ANALYSIS] = StageResult(
            stage=PipelineStage.ORGANIZER_AGENT_ANALYSIS,
            success=False,
            error="Vision analysis failed",
        )

        d = result.to_dict()

        assert d["success"] is False
        assert d["error"] == "Vision analysis failed"
        assert d["stage"] == "organizer_agent_analysis"


class TestStageResult:
    """Tests for StageResult dataclass."""

    def test_default_values(self) -> None:
        """Default values should be correctly initialized."""
        result = StageResult(stage=PipelineStage.ORGANIZER_AGENT_ANALYSIS, success=True)

        assert result.processing_time == 0.0
        assert result.error is None
        assert result.metadata == {}

    def test_with_metadata(self) -> None:
        """Metadata should be stored correctly."""
        result = StageResult(
            stage=PipelineStage.ENTITY_ENRICHMENT,
            success=True,
            metadata={"entities_enriched": 10},
        )

        assert result.metadata["entities_enriched"] == 10


class TestEnrichmentServicePipeline:
    """Tests for EnrichmentService pipeline execution."""

    @pytest.mark.asyncio
    async def test_run_pipeline_all_stages_succeed(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """All stages succeeding should result in success."""
        mock_pre_processor = MagicMock()
        mock_pre_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=True, processing_time=1.0)
        )

        mock_deep_processor = MagicMock()
        mock_deep_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=True, processing_time=2.0, entities_enriched=5)
        )

        mock_copywriter_stage = MagicMock()
        mock_copywriter_stage.process = AsyncMock(
            return_value=MockProcessorResult(success=True, processing_time=0.5)
        )

        with (
            patch.object(
                enrichment_service,
                "_get_pre_enrichment_processor",
                return_value=mock_pre_processor,
            ),
            patch.object(
                enrichment_service,
                "_get_deep_enrichment_processor",
                return_value=mock_deep_processor,
            ),
            patch.object(
                enrichment_service, "_get_copywriter_stage", return_value=mock_copywriter_stage
            ),
        ):
            result = await enrichment_service.run_pipeline("test-poster-123")

        assert result.success is True
        assert len(result.stages_completed) == 3
        assert PipelineStage.ORGANIZER_AGENT_ANALYSIS in result.stages_completed
        assert PipelineStage.ENTITY_ENRICHMENT in result.stages_completed
        assert PipelineStage.COPYWRITING in result.stages_completed
        assert result.final_error is None

    @pytest.mark.asyncio
    async def test_run_pipeline_stage1_fails(self, enrichment_service: EnrichmentService) -> None:
        """Stage 1 failure should stop pipeline and report error."""
        mock_pre_processor = MagicMock()
        mock_pre_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=False, error="Vision analysis failed")
        )

        with patch.object(
            enrichment_service,
            "_get_pre_enrichment_processor",
            return_value=mock_pre_processor,
        ):
            result = await enrichment_service.run_pipeline("test-poster-123")

        assert result.success is False
        assert len(result.stages_completed) == 0
        assert result.final_error == "Vision analysis failed"

    @pytest.mark.asyncio
    async def test_run_pipeline_stage2_fails(self, enrichment_service: EnrichmentService) -> None:
        """Stage 2 failure should stop after stage 1."""
        mock_pre_processor = MagicMock()
        mock_pre_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=True, processing_time=1.0)
        )

        mock_deep_processor = MagicMock()
        mock_deep_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=False, error="Entity enrichment failed")
        )

        with (
            patch.object(
                enrichment_service,
                "_get_pre_enrichment_processor",
                return_value=mock_pre_processor,
            ),
            patch.object(
                enrichment_service,
                "_get_deep_enrichment_processor",
                return_value=mock_deep_processor,
            ),
        ):
            result = await enrichment_service.run_pipeline("test-poster-123")

        assert result.success is False
        assert len(result.stages_completed) == 1
        assert PipelineStage.ORGANIZER_AGENT_ANALYSIS in result.stages_completed
        assert result.final_error == "Entity enrichment failed"

    @pytest.mark.asyncio
    async def test_run_pipeline_stage3_fails(self, enrichment_service: EnrichmentService) -> None:
        """Stage 3 failure should stop after stage 2."""
        mock_pre_processor = MagicMock()
        mock_pre_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=True, processing_time=1.0)
        )

        mock_deep_processor = MagicMock()
        mock_deep_processor.process = AsyncMock(
            return_value=MockProcessorResult(success=True, processing_time=2.0)
        )

        mock_copywriter_stage = MagicMock()
        mock_copywriter_stage.process = AsyncMock(
            return_value=MockProcessorResult(success=False, error="Compilation failed")
        )

        with (
            patch.object(
                enrichment_service,
                "_get_pre_enrichment_processor",
                return_value=mock_pre_processor,
            ),
            patch.object(
                enrichment_service,
                "_get_deep_enrichment_processor",
                return_value=mock_deep_processor,
            ),
            patch.object(
                enrichment_service, "_get_copywriter_stage", return_value=mock_copywriter_stage
            ),
        ):
            result = await enrichment_service.run_pipeline("test-poster-123")

        assert result.success is False
        assert len(result.stages_completed) == 2
        assert PipelineStage.COPYWRITING not in result.stages_completed
        assert result.final_error == "Compilation failed"

    @pytest.mark.asyncio
    async def test_run_pipeline_exception_handling(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Exceptions should be caught and reported as stage failures."""
        mock_pre_processor = MagicMock()
        mock_pre_processor.process = AsyncMock(side_effect=RuntimeError("Unexpected error"))

        with patch.object(
            enrichment_service,
            "_get_pre_enrichment_processor",
            return_value=mock_pre_processor,
        ):
            result = await enrichment_service.run_pipeline("test-poster-123")

        assert result.success is False
        assert "Unexpected error" in str(result.final_error)


class TestEnrichmentServiceMarkFailed:
    """Tests for mark_failed functionality."""

    @pytest.mark.asyncio
    async def test_mark_failed_updates_database(
        self, enrichment_service: EnrichmentService, mock_db_pool: MagicMock
    ) -> None:
        """mark_failed should update poster status in database."""
        await enrichment_service.mark_failed("test-poster-123", "Test error message")

        call_args_list = mock_db_pool._mock_conn.execute.call_args_list
        assert len(call_args_list) == 2

        poster_call = call_args_list[0]
        assert "UPDATE posters" in poster_call[0][0]
        assert "status = 'failed'" in poster_call[0][0]
        assert poster_call[0][1] == "test-poster-123"
        assert poster_call[0][2] == "Test error message"

        draft_call = call_args_list[1]
        assert "UPDATE poster_drafts" in draft_call[0][0]
        assert draft_call[0][1] == "test-poster-123"
        assert draft_call[0][2] == "failed"
        assert draft_call[0][3] == "Test error message"

    @pytest.mark.asyncio
    async def test_mark_failed_truncates_long_error(
        self, enrichment_service: EnrichmentService, mock_db_pool: MagicMock
    ) -> None:
        """Long error messages should be truncated to 500 chars."""
        long_error = "x" * 1000

        await enrichment_service.mark_failed("test-poster-123", long_error)

        call_args_list = mock_db_pool._mock_conn.execute.call_args_list
        assert len(call_args_list[0][0][2]) == 500
        assert len(call_args_list[1][0][3]) == 500

    @pytest.mark.asyncio
    async def test_mark_failed_raises_on_db_error(
        self, enrichment_service: EnrichmentService, mock_db_pool: MagicMock
    ) -> None:
        """Database errors should be re-raised."""
        mock_db_pool._mock_conn.execute.side_effect = RuntimeError("DB connection failed")

        with pytest.raises(RuntimeError, match="DB connection failed"):
            await enrichment_service.mark_failed("test-poster-123", "Test error")


class TestPipelineStageEnum:
    """Tests for PipelineStage enum."""

    def test_stage_values(self) -> None:
        """Stage enum values should match expected strings."""
        assert PipelineStage.ORGANIZER_AGENT_ANALYSIS.value == "organizer_agent_analysis"
        assert PipelineStage.ENTITY_ENRICHMENT.value == "entity_enrichment"
        assert PipelineStage.COPYWRITING.value == "copywriting"

    def test_stage_count(self) -> None:
        """Should have exactly 3 stages."""
        assert len(PipelineStage) == 3


class TestExecuteStage:
    """Tests for the unified _execute_stage method."""

    @pytest.mark.asyncio
    async def test_execute_stage_success_without_metadata(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Stage execution should succeed and return correct timing."""

        async def mock_process() -> MockProcessorResult:
            return MockProcessorResult(success=True, processing_time=2.5)

        result = await enrichment_service._execute_stage(
            PipelineStage.ORGANIZER_AGENT_ANALYSIS,
            "test-poster-123",
            mock_process(),
        )

        assert result.success is True
        assert result.stage == PipelineStage.ORGANIZER_AGENT_ANALYSIS
        assert result.processing_time == 2.5
        assert result.error is None
        assert result.metadata == {}

    @pytest.mark.asyncio
    async def test_execute_stage_success_with_metadata_extractor(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Stage execution with metadata extractor should include metadata."""

        async def mock_process() -> MockProcessorResult:
            return MockProcessorResult(success=True, processing_time=1.5, entities_enriched=7)

        def extract_metadata(r: Any) -> dict[str, Any]:
            return {"entities_enriched": r.entities_enriched, "custom_field": "test"}

        result = await enrichment_service._execute_stage(
            PipelineStage.ENTITY_ENRICHMENT,
            "test-poster-123",
            mock_process(),
            metadata_extractor=extract_metadata,
        )

        assert result.success is True
        assert result.metadata["entities_enriched"] == 7
        assert result.metadata["custom_field"] == "test"

    @pytest.mark.asyncio
    async def test_execute_stage_failure_returns_error(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Failed stage execution should return error message."""

        async def mock_process() -> MockProcessorResult:
            return MockProcessorResult(
                success=False, processing_time=0.5, error="Processing failed"
            )

        result = await enrichment_service._execute_stage(
            PipelineStage.COPYWRITING,
            "test-poster-123",
            mock_process(),
        )

        assert result.success is False
        assert result.error == "Processing failed"
        assert result.processing_time == 0.5

    @pytest.mark.asyncio
    async def test_execute_stage_exception_is_caught(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Exceptions during stage execution should be caught and reported."""

        async def mock_process() -> MockProcessorResult:
            raise RuntimeError("Unexpected explosion")

        result = await enrichment_service._execute_stage(
            PipelineStage.ORGANIZER_AGENT_ANALYSIS,
            "test-poster-123",
            mock_process(),
        )

        assert result.success is False
        assert "Unexpected explosion" in str(result.error)
        assert result.stage == PipelineStage.ORGANIZER_AGENT_ANALYSIS

    @pytest.mark.asyncio
    async def test_execute_stage_works_for_vision_stage(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Execute stage should handle vision analysis processor."""

        async def mock_vision_process() -> MockProcessorResult:
            return MockProcessorResult(success=True, processing_time=1.0)

        result = await enrichment_service._execute_stage(
            PipelineStage.ORGANIZER_AGENT_ANALYSIS,
            "test-123",
            mock_vision_process(),
        )
        assert result.success is True
        assert result.processing_time == 1.0
        assert result.stage == PipelineStage.ORGANIZER_AGENT_ANALYSIS

    @pytest.mark.asyncio
    async def test_execute_stage_works_for_compilation_stage(
        self, enrichment_service: EnrichmentService
    ) -> None:
        """Execute stage should handle compilation processor."""

        async def mock_compile() -> MockProcessorResult:
            return MockProcessorResult(success=True, processing_time=2.0)

        result = await enrichment_service._execute_stage(
            PipelineStage.COPYWRITING,
            "test-123",
            mock_compile(),
        )
        assert result.success is True
        assert result.processing_time == 2.0
        assert result.stage == PipelineStage.COPYWRITING
