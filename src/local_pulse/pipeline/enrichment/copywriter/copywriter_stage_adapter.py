"""
Copywriter Stage Adapter - Wraps CopywriterAgent in the BaseEnrichmentProcessor lifecycle.

Purpose:
    Makes copywriting conform to the same stage lifecycle as pre-enrichment and
    deep-enrichment.  ``EnrichmentService`` can treat all three stages uniformly
    without special-casing run-id generation or cost flushing for copywriting.

Design:
    - Extends ``BaseEnrichmentProcessor`` so ``process()`` handles run-id
      generation, cost flushing, status updates, and error wrapping.
    - Delegates the actual copywriting work to ``CopywriterAgent.write()``.
"""

from __future__ import annotations

from dataclasses import dataclass

import asyncpg

from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import (
    CopywriterAgent,
    CopywriterResult,
)
from local_pulse.pipeline.enrichment.core.base_processor import (
    BaseEnrichmentProcessor,
    EventRepositoryProtocol,
    PosterRepositoryProtocol,
)


@dataclass
class CopywriterStageResult(CopywriterResult):
    """
    Result wrapper that is compatible with ``BaseEnrichmentProcessor``
    while carrying the same fields as ``CopywriterResult``.
    """


class CopywriterStageAdapter(BaseEnrichmentProcessor["CopywriterStageResult"]):
    """
    Adapter that wraps ``CopywriterAgent`` in the ``BaseEnrichmentProcessor``
    lifecycle contract.

    This means:
    - ``process()`` generates a run_id automatically
    - Cost metrics are flushed by the base class on success
    - Status is updated to "compiled" by the base class on success
    - Errors are wrapped uniformly
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        poster_repo: PosterRepositoryProtocol,
        event_repo: EventRepositoryProtocol,
        copywriter: CopywriterAgent | None = None,
    ) -> None:
        """
        Initialize copywriter stage adapter.

        @param db_pool: Database connection pool
        @param config: Worker configuration
        @param poster_repo: Poster repository (DIP - required)
        @param event_repo: Event repository (DIP - required)
        @param copywriter: Optional CopywriterAgent instance (DIP)
        """
        super().__init__(
            db_pool,
            config,
            poster_repo=poster_repo,
            event_repo=event_repo,
        )
        self._copywriter = copywriter or CopywriterAgent(db_pool, config)

    @property
    def stage_name(self) -> str:
        return "compile"

    def _get_final_status(self) -> str:
        return "compiled"

    def _create_error_result(
        self,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> CopywriterStageResult:
        return CopywriterStageResult(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )

    async def _execute(
        self,
        poster_id: str,
        run_id: str,
        *,
        force: bool = False,
    ) -> CopywriterStageResult:
        """
        Delegate to the underlying CopywriterAgent.

        The run_id produced by ``BaseEnrichmentProcessor.process()`` is forwarded
        so that OpenRouter calls are properly attributed for cost tracking.
        """
        result = await self._copywriter.write(
            poster_id,
            force=force,
            run_id=run_id,
        )

        return CopywriterStageResult(
            success=result.success,
            poster_id=result.poster_id,
            pulse_script=result.pulse_script,
            processing_time=result.processing_time,
            error=result.error,
        )


def build_copywriter_stage_adapter(
    db_pool: asyncpg.Pool,
    config: WorkerConfig,
) -> CopywriterStageAdapter:
    """
    Factory that builds a ``CopywriterStageAdapter`` with all its dependencies.

    @param db_pool: Database connection pool
    @param config: Worker configuration
    @return: Fully wired CopywriterStageAdapter
    """
    from local_pulse.pipeline.enrichment.repositories import EventRepository, PosterRepository

    return CopywriterStageAdapter(
        db_pool,
        config,
        poster_repo=PosterRepository(db_pool),
        event_repo=EventRepository(db_pool),
    )
