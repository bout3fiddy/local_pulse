"""
Base Enrichment Processor - Template Method Pattern for Pipeline Stages

Purpose:
    Provides a common base class for enrichment processors (PreEnrichment, DeepEnrichment).
    Eliminates code duplication by extracting shared initialization, process flow, and cleanup.

Architecture:
    Uses the Template Method design pattern:
    - Base class defines the algorithm skeleton in `process()`
    - Subclasses implement abstract methods for stage-specific logic
    - Common operations (timing, logging, cost tracking, status updates) are centralized

Design Principles:
    - DRY: Common code lives in one place
    - OCP: New processors extend base class without modifying it
    - SRP: Base handles orchestration, subclasses handle domain logic
    - DIP: Depends on repository abstractions (Protocols), not concrete implementations
"""

import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic, Optional, Protocol, TypeVar

import asyncpg

from apps.enrichment.config import WorkerConfig
from apps.enrichment.utils.cost_calculator import get_global_cost_tracker

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


# =============================================================================
# Repository Protocols (DIP: Depend on abstractions, not concretions)
# =============================================================================


class PosterRepositoryProtocol(Protocol):
    """
    Protocol defining the poster repository interface.

    DIP: BaseEnrichmentProcessor depends on this abstraction rather than
    the concrete PosterRepository class, enabling dependency injection.
    """

    async def update_status(self, poster_id: str, status: str) -> None:
        """Update poster status in database."""
        ...

    async def mark_rejected(
        self, poster_id: str, rejection_reason: str, rejection_details: str = ""
    ) -> None:
        """Mark poster as rejected with reason."""
        ...

    async def load_metadata(self, poster_id: str) -> Optional[dict[str, Any]]:
        """Load poster metadata from database."""
        ...

    async def flush_cost_metrics(
        self,
        poster_id: str,
        run_id: str,
        stage: str,
        cost_tracker: Any,
    ) -> None:
        """Flush cost metrics to database."""
        ...


class EventRepositoryProtocol(Protocol):
    """
    Protocol defining the event repository interface.

    DIP: BaseEnrichmentProcessor depends on this abstraction rather than
    the concrete EventRepository class, enabling dependency injection.
    """

    async def store_events(
        self,
        poster_id: str,
        events: list[dict[str, Any]],
        *,
        preserve_series: bool = True,
    ) -> int:
        """Store extracted events from vision analysis."""
        ...


@dataclass
class EnrichmentResult:
    """
    Base result container for enrichment processing.

    Subclasses can extend this for stage-specific fields while maintaining
    a consistent interface for success/failure handling.

    @param success: Whether processing succeeded
    @param poster_id: UUID of processed poster
    @param processing_time: Total processing time in seconds
    @param error: Error message if failed
    """

    success: bool
    poster_id: str
    processing_time: float = 0.0
    error: Optional[str] = None


# TypeVar for generic result types in subclasses
TResult = TypeVar("TResult", bound=EnrichmentResult)


class BaseEnrichmentProcessor(ABC, Generic[TResult]):
    """
    Abstract base class for enrichment processors.

    Implements the Template Method pattern: the `process()` method defines
    the algorithm skeleton, while subclasses override abstract methods
    for stage-specific behavior.

    Common functionality centralized here:
    - Database pool and config management
    - Repository initialization (PosterRepository, EventRepository)
    - Process timing and run ID generation
    - Cost metric flushing
    - Status updates
    - Error handling and result creation

    Usage:
        class MyProcessor(BaseEnrichmentProcessor[MyResult]):
            @property
            def stage_name(self) -> str:
                return "my_stage"

            async def _execute(self, poster_id: str, ...) -> MyResult:
                # Stage-specific logic
                pass

            def _create_error_result(self, poster_id: str, ...) -> MyResult:
                return MyResult(success=False, ...)
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        poster_repo: PosterRepositoryProtocol | None = None,
        event_repo: EventRepositoryProtocol | None = None,
    ):
        """
        Initialize base processor with database pool and config.

        DIP: Repositories are injected as abstractions (Protocols). If not
        provided, creates default concrete implementations for backward
        compatibility.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param config: Worker configuration
        @type config: WorkerConfig
        @param poster_repo: Optional poster repository (DIP)
        @type poster_repo: PosterRepositoryProtocol | None
        @param event_repo: Optional event repository (DIP)
        @type event_repo: EventRepositoryProtocol | None
        """
        self.db_pool = db_pool
        self.config = config

        # DIP: Accept injected repositories or create defaults
        # Import here to avoid circular imports at module level
        if poster_repo is not None:
            self.poster_repo: PosterRepositoryProtocol = poster_repo
        else:
            from apps.enrichment.repositories import PosterRepository

            self.poster_repo = PosterRepository(db_pool)

        if event_repo is not None:
            self.event_repo: EventRepositoryProtocol = event_repo
        else:
            from apps.enrichment.repositories import EventRepository

            self.event_repo = EventRepository(db_pool)

    @property
    @abstractmethod
    def stage_name(self) -> str:
        """
        Return the stage name for logging and cost tracking.

        Examples: "pre_enrichment", "deep_enrichment"

        @return: Stage identifier string
        @rtype: str
        """

    @abstractmethod
    async def _execute(
        self,
        poster_id: str,
        run_id: str,
        *,
        force: bool = False,
    ) -> TResult:
        """
        Execute stage-specific enrichment logic.

        Subclasses implement this method with their domain-specific processing.
        The base class handles timing, error wrapping, and cleanup.

        @param poster_id: UUID of poster to process
        @type poster_id: str
        @param run_id: Unique run identifier for this execution
        @type run_id: str
        @param force: If True, bypass caches and force re-processing
        @type force: bool
        @return: Stage-specific result object
        @rtype: TResult
        """

    @abstractmethod
    def _create_error_result(
        self,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> TResult:
        """
        Create an error result for this stage.

        Each stage has its own result type with stage-specific fields,
        so subclasses must implement this factory method.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param error: Error message
        @type error: str
        @param processing_time: Time elapsed before failure
        @type processing_time: float
        @return: Stage-specific error result
        @rtype: TResult
        """

    @abstractmethod
    def _get_final_status(self) -> str:
        """
        Return the status to set on successful completion.

        Different stages may set different statuses:
        - pre_enrichment: "enriched" (ready for deep enrichment)
        - deep_enrichment: "enriched" (fully enriched)

        @return: Status string for poster
        @rtype: str
        """

    async def process(self, poster_id: str, *, force: bool = False) -> TResult:
        """
        Process poster through this enrichment stage.

        Template method that defines the processing algorithm:
        1. Generate run_id and start timing
        2. Log start
        3. Execute stage-specific logic (delegated to _execute)
        4. Flush cost metrics
        5. Log completion
        6. Return result

        Error handling wraps the entire flow and returns error result on failure.

        @param poster_id: UUID of poster to process
        @type poster_id: str
        @param force: If True, bypass caches and force re-processing
        @type force: bool
        @return: Processing result
        @rtype: TResult
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())

        # Log start
        force_suffix = " (FORCE MODE)" if force else ""
        logger.info(
            f"📸 Starting {self.stage_name}{force_suffix} for "
            f"poster_id={poster_id}, run_id={run_id}"
        )

        try:
            # Execute stage-specific logic
            result = await self._execute(poster_id, run_id, force=force)

            # Flush cost metrics to database
            if result.success:
                logger.info("💰 Flushing cost metrics to database...")
                cost_tracker = get_global_cost_tracker()
                await self.poster_repo.flush_cost_metrics(
                    poster_id, run_id, self.stage_name, cost_tracker
                )

            # Update result with final processing time
            processing_time = time.time() - start_time
            result.processing_time = processing_time

            # Log completion
            if result.success:
                logger.info(f"✅ {self.stage_name} complete: {processing_time:.2f}s")
            else:
                logger.warning(f"⚠️  {self.stage_name} completed with error: {result.error}")

            return result

        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"❌ {self.stage_name} failed: {e}", exc_info=True)
            return self._create_error_result(
                poster_id=poster_id,
                error=str(e),
                processing_time=processing_time,
            )

    async def _load_poster_metadata(self, poster_id: str) -> Optional[dict[str, Any]]:
        """
        Load poster metadata from database.

        Common operation used by multiple stages. Subclasses can override
        if they need different fields.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Poster metadata dict or None if not found
        @rtype: Optional[Dict[str, Any]]
        """
        query = """
            SELECT
                poster_id,
                file_path,
                website_url,
                status,
                user_provided_urls,
                location_hint,
                extra_context,
                ticketing_url,
                region
            FROM posters
            WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        return dict(row)

    async def _update_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status via repository.

        Convenience method that delegates to poster_repo.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value
        @type status: str
        """
        await self.poster_repo.update_status(poster_id, status)
