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
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional, Protocol

import asyncpg

logger = logging.getLogger(__name__)


class PipelineStage(Enum):
    """Pipeline stage identifiers."""

    VISION_ANALYSIS = "vision_analysis"
    ENTITY_ENRICHMENT = "entity_enrichment"
    COMPILATION = "compilation"


@dataclass
class StageResult:
    """Result from a single pipeline stage."""

    stage: PipelineStage
    success: bool
    processing_time: float = 0.0
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineResult:
    """Result from the full pipeline execution."""

    poster_id: str
    success: bool
    stages_completed: list[PipelineStage] = field(default_factory=list)
    stage_results: dict[PipelineStage, StageResult] = field(default_factory=dict)
    final_error: Optional[str] = None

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
    ):
        """
        Initialize the enrichment service.

        @param db_pool: Database connection pool
        @param config: Worker configuration
        """
        self.db_pool = db_pool
        self.config = config
        self._processor_cache: dict[PipelineStage, Any] = {}

    def _get_pre_enrichment_processor(self) -> Any:
        """Get or create PreEnrichmentProcessor."""
        if PipelineStage.VISION_ANALYSIS not in self._processor_cache:
            from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

            self._processor_cache[PipelineStage.VISION_ANALYSIS] = PreEnrichmentProcessor(
                self.db_pool, self.config
            )
        return self._processor_cache[PipelineStage.VISION_ANALYSIS]

    def _get_deep_enrichment_processor(self) -> Any:
        """Get or create DeepEnrichmentProcessor."""
        if PipelineStage.ENTITY_ENRICHMENT not in self._processor_cache:
            from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

            self._processor_cache[PipelineStage.ENTITY_ENRICHMENT] = DeepEnrichmentProcessor(
                self.db_pool, self.config
            )
        return self._processor_cache[PipelineStage.ENTITY_ENRICHMENT]

    def _get_compiler(self) -> Any:
        """Get or create PulseScriptCompiler."""
        if PipelineStage.COMPILATION not in self._processor_cache:
            from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler

            self._processor_cache[PipelineStage.COMPILATION] = PulseScriptCompiler(
                self.db_pool, self.config
            )
        return self._processor_cache[PipelineStage.COMPILATION]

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
        result = PipelineResult(poster_id=poster_id, success=False)

        # Stage 1: Vision Analysis & Context Building
        stage1_result = await self._run_stage(
            PipelineStage.VISION_ANALYSIS,
            poster_id,
            self._get_pre_enrichment_processor(),
        )
        result.stage_results[PipelineStage.VISION_ANALYSIS] = stage1_result

        if not stage1_result.success:
            result.final_error = stage1_result.error
            return result

        result.stages_completed.append(PipelineStage.VISION_ANALYSIS)
        logger.info(
            f"✅ Stage 1 (vision_analysis) completed for {poster_id} "
            f"({stage1_result.processing_time:.2f}s)"
        )

        # Stage 2: Entity Enrichment
        stage2_result = await self._run_stage(
            PipelineStage.ENTITY_ENRICHMENT,
            poster_id,
            self._get_deep_enrichment_processor(),
        )
        result.stage_results[PipelineStage.ENTITY_ENRICHMENT] = stage2_result

        if not stage2_result.success:
            result.final_error = stage2_result.error
            return result

        result.stages_completed.append(PipelineStage.ENTITY_ENRICHMENT)
        logger.info(
            f"✅ Stage 2 (entity_enrichment) completed for {poster_id} "
            f"({stage2_result.processing_time:.2f}s)"
        )

        # Stage 3: PulseScript Compilation
        compiler = self._get_compiler()
        stage3_result = await self._run_compilation_stage(
            PipelineStage.COMPILATION,
            poster_id,
            compiler,
        )
        result.stage_results[PipelineStage.COMPILATION] = stage3_result

        if not stage3_result.success:
            result.final_error = stage3_result.error
            return result

        result.stages_completed.append(PipelineStage.COMPILATION)
        logger.info(
            f"✅ Stage 3 (compilation) completed for {poster_id} "
            f"({stage3_result.processing_time:.2f}s)"
        )

        result.success = True
        return result

    async def _run_stage(
        self,
        stage: PipelineStage,
        poster_id: str,
        processor: Any,
    ) -> StageResult:
        """
        Run a single pipeline stage.

        @param stage: Stage identifier
        @param poster_id: Poster to process
        @param processor: Processor instance
        @return: StageResult
        """
        try:
            result = await processor.process(poster_id)

            return StageResult(
                stage=stage,
                success=result.success,
                processing_time=result.processing_time,
                error=result.error if not result.success else None,
                metadata={
                    "entities_enriched": getattr(result, "entities_enriched", 0),
                },
            )
        except Exception as e:
            logger.error(f"❌ Stage {stage.value} failed for {poster_id}: {e}", exc_info=True)
            return StageResult(
                stage=stage,
                success=False,
                error=str(e),
            )

    async def _run_compilation_stage(
        self,
        stage: PipelineStage,
        poster_id: str,
        compiler: Any,
    ) -> StageResult:
        """
        Run the compilation stage (has different method signature).

        @param stage: Stage identifier
        @param poster_id: Poster to process
        @param compiler: Compiler instance
        @return: StageResult
        """
        try:
            result = await compiler.compile(poster_id, force=True)

            return StageResult(
                stage=stage,
                success=result.success,
                processing_time=result.processing_time,
                error=result.error if not result.success else None,
            )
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
        try:
            async with self.db_pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE posters
                    SET status = 'failed', failed_reason = $2
                    WHERE poster_id = $1
                    """,
                    poster_id,
                    error_message[:500],  # Limit error message length
                )
            logger.info(f"⚠️  Marked poster_id={poster_id} as failed")
        except Exception as e:
            logger.error(f"❌ Failed to mark poster as failed: {e}")
            raise
