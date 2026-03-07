"""
Compiler Stage Adapter - Wraps PulseScriptCompiler in the BaseEnrichmentProcessor lifecycle.

Purpose:
    Makes compilation conform to the same stage lifecycle as pre-enrichment and
    deep-enrichment.  ``EnrichmentService`` can treat all three stages uniformly
    without special-casing run-id generation or cost flushing for compilation.

Design:
    - Extends ``BaseEnrichmentProcessor`` so ``process()`` handles run-id
      generation, cost flushing, status updates, and error wrapping.
    - Delegates the actual compilation work to ``PulseScriptCompiler.compile()``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import asyncpg

from local_pulse.pipeline.enrichment.compiler.pulse_compiler import (
    CompilationResult,
    PulseScriptCompiler,
)
from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.core.base_processor import (
    BaseEnrichmentProcessor,
    EventRepositoryProtocol,
    PosterRepositoryProtocol,
)

if TYPE_CHECKING:
    pass


@dataclass
class CompilerStageResult(CompilationResult):
    """
    Result wrapper that is compatible with ``BaseEnrichmentProcessor``
    while carrying the same fields as ``CompilationResult``.
    """


class CompilerStageAdapter(BaseEnrichmentProcessor["CompilerStageResult"]):
    """
    Adapter that wraps ``PulseScriptCompiler`` in the ``BaseEnrichmentProcessor``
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
        compiler: PulseScriptCompiler | None = None,
    ) -> None:
        """
        Initialize compiler stage adapter.

        @param db_pool: Database connection pool
        @param config: Worker configuration
        @param poster_repo: Poster repository (DIP - required)
        @param event_repo: Event repository (DIP - required)
        @param compiler: Optional PulseScriptCompiler instance (DIP)
        """
        super().__init__(
            db_pool,
            config,
            poster_repo=poster_repo,
            event_repo=event_repo,
        )
        self._compiler = compiler or PulseScriptCompiler(db_pool, config)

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
    ) -> CompilerStageResult:
        return CompilerStageResult(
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
    ) -> CompilerStageResult:
        """
        Delegate to the underlying PulseScriptCompiler.

        The run_id produced by ``BaseEnrichmentProcessor.process()`` is forwarded
        so that OpenRouter calls are properly attributed for cost tracking.
        """
        result = await self._compiler.compile(
            poster_id,
            force=force,
            run_id=run_id,
        )

        return CompilerStageResult(
            success=result.success,
            poster_id=result.poster_id,
            pulse_script=result.pulse_script,
            processing_time=result.processing_time,
            error=result.error,
        )


def build_compiler_stage_adapter(
    db_pool: asyncpg.Pool,
    config: WorkerConfig,
) -> CompilerStageAdapter:
    """
    Factory that builds a ``CompilerStageAdapter`` with all its dependencies.

    @param db_pool: Database connection pool
    @param config: Worker configuration
    @return: Fully wired CompilerStageAdapter
    """
    from local_pulse.pipeline.enrichment.repositories import EventRepository, PosterRepository

    return CompilerStageAdapter(
        db_pool,
        config,
        poster_repo=PosterRepository(db_pool),
        event_repo=EventRepository(db_pool),
    )
