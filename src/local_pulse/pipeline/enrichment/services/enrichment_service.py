"""
Enrichment Service - Pipeline Orchestration Layer.

Purpose:
    Orchestrates the multi-stage enrichment pipeline, separating business logic
    from the HTTP layer. Follows Single Responsibility Principle by handling
    only pipeline orchestration.

Design Principles:
    - SRP: Orchestrates pipeline, doesn't handle HTTP concerns
    - DIP: Depends on abstractions (processor interfaces)
    - OCP: New stages can be added via configuration
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

import asyncpg

from local_pulse.pipeline.enrichment.services.pipeline_stage import PipelineStage
from local_pulse.pipeline.enrichment.utils.metrics import increment_metric
from local_pulse.pipeline.metrics.cost_calculator import get_global_cost_tracker

if TYPE_CHECKING:
    from local_pulse.pipeline.enrichment.core.base_processor import PosterRepositoryProtocol

logger = logging.getLogger(__name__)


@dataclass
class StageResult:
    """Result from a single pipeline stage."""

    stage: PipelineStage
    success: bool
    processing_time: float = 0.0
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PipelineStageConfig:
    """Declarative stage wiring for pipeline execution."""

    stage: PipelineStage
    runner: Callable[[str], Awaitable[Any]]
    metadata_extractor: Callable[[Any], dict[str, Any]] | None = None


@dataclass
class PipelineResult:
    """Result from the full pipeline execution."""

    poster_id: str
    success: bool
    stages_completed: list[PipelineStage] = field(default_factory=list)
    stage_results: dict[PipelineStage, StageResult] = field(default_factory=dict)
    final_error: str | None = None

    @property
    def total_time(self) -> float:
        """Total processing time across all stages."""
        return sum(r.processing_time for r in self.stage_results.values())

    def to_dict(self) -> dict[str, Any]:
        """Convert to API response format."""
        result: dict[str, Any] = {
            "poster_id": self.poster_id,
            "success": self.success,
        }

        # Add timing for each completed stage
        if PipelineStage.VISION_ANALYSIS in self.stage_results:
            result["vision_time"] = self.stage_results[
                PipelineStage.VISION_ANALYSIS
            ].processing_time

        if PipelineStage.ENTITY_ENRICHMENT in self.stage_results:
            enrichment_result = self.stage_results[PipelineStage.ENTITY_ENRICHMENT]
            result["enrichment_time"] = enrichment_result.processing_time
            result["entities_enriched"] = enrichment_result.metadata.get("entities_enriched", 0)

        if PipelineStage.COMPILATION in self.stage_results:
            result["compilation_time"] = self.stage_results[
                PipelineStage.COMPILATION
            ].processing_time

        if self.final_error:
            result["error"] = self.final_error
            # Determine which stage failed
            for stage in [
                PipelineStage.COMPILATION,
                PipelineStage.ENTITY_ENRICHMENT,
                PipelineStage.VISION_ANALYSIS,
            ]:
                if stage in self.stage_results and not self.stage_results[stage].success:
                    result["stage"] = stage.value
                    break

        return result


class StageProcessor(Protocol):
    """Protocol for stage processors."""

    async def process(self, poster_id: str) -> Any:
        """
        Process a poster through this stage.

        @param poster_id: UUID of poster to process
        @return: Result object with success, error, processing_time attributes
        """
        ...


class EnrichmentService:
    """
    Orchestrates the multi-stage enrichment pipeline.

    Follows:
    - SRP: Only handles pipeline orchestration
    - DIP: Depends on processor abstractions, not concrete implementations
    - OCP: New stages can be added without modifying existing code
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: Any,
        poster_repository: "PosterRepositoryProtocol | None" = None,
    ) -> None:
        """
        Initialize the enrichment service.

        Follows the standard service initialization pattern:
        - Required: db_pool (database connection pool)
        - Required: config (worker configuration)
        - Optional: Dependency injection for testability (poster_repository)

        Dependencies are accepted as optional parameters with sensible defaults,
        enabling both production use (with defaults) and testing (with mocks).

        @param db_pool: Database connection pool for async database operations
        @param config: Worker configuration containing processing settings
        @param poster_repository: Optional poster repository for DIP compliance.
            If None, creates default PosterRepository(db_pool).
        """
        self.db_pool = db_pool
        self.config = config
        self._processor_cache: dict[PipelineStage, Any] = {}
        self._last_compile_run_id: str | None = None

        # DIP: Accept injected repository or create default
        if poster_repository is not None:
            self._poster_repository = poster_repository
        else:
            from local_pulse.pipeline.enrichment.repositories.poster_repository import (
                PosterRepository,
            )

            self._poster_repository = PosterRepository(db_pool)

    def _get_pre_enrichment_processor(self) -> Any:
        """Get or create PreEnrichmentProcessor."""
        if PipelineStage.VISION_ANALYSIS not in self._processor_cache:
            from local_pulse.pipeline.enrichment.pre_enrichment import PreEnrichmentProcessor

            self._processor_cache[PipelineStage.VISION_ANALYSIS] = PreEnrichmentProcessor(
                self.db_pool, self.config
            )
        return self._processor_cache[PipelineStage.VISION_ANALYSIS]

    def _get_deep_enrichment_processor(self) -> Any:
        """Get or create DeepEnrichmentProcessor."""
        if PipelineStage.ENTITY_ENRICHMENT not in self._processor_cache:
            from local_pulse.pipeline.enrichment.deep_enrichment import DeepEnrichmentProcessor

            self._processor_cache[PipelineStage.ENTITY_ENRICHMENT] = DeepEnrichmentProcessor(
                self.db_pool, self.config
            )
        return self._processor_cache[PipelineStage.ENTITY_ENRICHMENT]

    def _get_compiler(self) -> Any:
        """Get or create PulseScriptCompiler."""
        if PipelineStage.COMPILATION not in self._processor_cache:
            from local_pulse.pipeline.enrichment.compiler.pulse_compiler import PulseScriptCompiler

            self._processor_cache[PipelineStage.COMPILATION] = PulseScriptCompiler(
                self.db_pool, self.config
            )
        return self._processor_cache[PipelineStage.COMPILATION]

    async def _compile_with_tracking(self, poster_id: str) -> Any:
        """
        Compile with a run_id so OpenRouter calls can be flushed under stage='compile'.
        """
        run_id = str(uuid.uuid4())
        self._last_compile_run_id = run_id
        return await self._get_compiler().compile(poster_id, force=False, run_id=run_id)

    async def _flush_compile_costs(self, poster_id: str) -> None:
        """
        Compilation is not a BaseEnrichmentProcessor stage, so it doesn't
        automatically flush cost metrics. Flush them explicitly here.
        """
        run_id = self._last_compile_run_id
        if not run_id:
            return

        try:
            tracker = get_global_cost_tracker()
            async with self.db_pool.acquire() as conn:
                await tracker.flush_to_db(poster_id, run_id, "compile", conn)
        except Exception as exc:
            # Metrics must never fail the pipeline.
            logger.warning("Failed to flush compile cost metrics: %s", exc, exc_info=True)
        finally:
            self._last_compile_run_id = None

    async def run_pipeline(self, poster_id: str) -> PipelineResult:
        """
        Run the full enrichment pipeline for a poster.

        Executes stages in order:
        1. Vision Analysis & Context Building
        2. Entity Enrichment
        3. PulseScript Compilation

        @param poster_id: UUID of poster to process
        @return: PipelineResult with stage outcomes
        """
        stages = self._build_pipeline_stages()
        return await self._run_pipeline_stages(poster_id, stages)

    async def _run_vision_analysis_stage(self, poster_id: str) -> Any:
        return await self._get_pre_enrichment_processor().process(poster_id)

    async def _run_entity_enrichment_stage(self, poster_id: str) -> Any:
        return await self._get_deep_enrichment_processor().process(poster_id)

    async def _run_compilation_stage(self, poster_id: str) -> Any:
        return await self._compile_with_tracking(poster_id)

    @staticmethod
    def _extract_entities_enriched_metadata(result: Any) -> dict[str, Any]:
        return {"entities_enriched": getattr(result, "entities_enriched", 0)}

    def _build_pipeline_stages(self) -> list[PipelineStageConfig]:
        return [
            PipelineStageConfig(
                stage=PipelineStage.VISION_ANALYSIS,
                runner=self._run_vision_analysis_stage,
            ),
            PipelineStageConfig(
                stage=PipelineStage.ENTITY_ENRICHMENT,
                runner=self._run_entity_enrichment_stage,
                metadata_extractor=self._extract_entities_enriched_metadata,
            ),
            PipelineStageConfig(
                stage=PipelineStage.COMPILATION,
                runner=self._run_compilation_stage,
            ),
        ]

    async def _run_pipeline_stages(
        self,
        poster_id: str,
        stages: list[PipelineStageConfig],
    ) -> PipelineResult:
        result = PipelineResult(poster_id=poster_id, success=False)

        for stage_num, stage_config in enumerate(stages, 1):
            stage_result = await self._execute_stage(
                stage_config.stage,
                poster_id,
                stage_config.runner(poster_id),
                stage_config.metadata_extractor,
            )
            result.stage_results[stage_config.stage] = stage_result

            if not stage_result.success:
                result.final_error = stage_result.error
                return result

            result.stages_completed.append(stage_config.stage)
            logger.info(
                f"✅ Stage {stage_num} ({stage_config.stage.value}) completed for {poster_id} "
                f"({stage_result.processing_time:.2f}s)"
            )
            if stage_config.stage == PipelineStage.COMPILATION:
                await self._flush_compile_costs(poster_id)

        result.success = True
        return result

    async def _execute_stage(
        self,
        stage: PipelineStage,
        poster_id: str,
        process_coro: Awaitable[Any],
        metadata_extractor: Callable[[Any], dict[str, Any]] | None = None,
    ) -> StageResult:
        """
        Execute a single pipeline stage with unified error handling.

        This method eliminates duplication between stage execution patterns by
        accepting the processing coroutine and an optional metadata extractor.

        @param stage: Stage identifier
        @param poster_id: Poster to process
        @param process_coro: Awaitable that performs the stage processing
        @param metadata_extractor: Optional function to extract metadata from result
        @return: StageResult with success, timing, and metadata
        """
        try:
            result = await process_coro

            metadata = metadata_extractor(result) if metadata_extractor else {}

            stage_result = StageResult(
                stage=stage,
                success=result.success,
                processing_time=result.processing_time,
                error=result.error if not result.success else None,
                metadata=metadata,
            )
            if not stage_result.success and stage == PipelineStage.COMPILATION:
                increment_metric("compile_failures")
            return stage_result
        except Exception as e:
            logger.error(f"❌ Stage {stage.value} failed for {poster_id}: {e}", exc_info=True)
            return StageResult(
                stage=stage,
                success=False,
                error=str(e),
            )

    async def mark_failed(self, poster_id: str, error_message: str) -> None:
        """
        Mark a poster as failed in the database.

        @param poster_id: Poster UUID
        @param error_message: Error description
        """
        await self._poster_repository.mark_failed(poster_id, error_message)

    async def mark_failed_from_result(self, result: PipelineResult) -> None:
        """
        Canonical failure marking for any caller (ingestion sync runner, pubsub worker, etc.).
        """
        if not result.final_error:
            return

        for stage in [
            PipelineStage.COMPILATION,
            PipelineStage.ENTITY_ENRICHMENT,
            PipelineStage.VISION_ANALYSIS,
        ]:
            stage_result = result.stage_results.get(stage)
            if stage_result and not stage_result.success:
                await self.mark_failed(
                    result.poster_id,
                    f"Stage ({stage.value}): {result.final_error}",
                )
                return

        await self.mark_failed(result.poster_id, result.final_error)
