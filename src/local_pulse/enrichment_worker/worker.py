"""
Enrichment Worker - Service Lifecycle Manager

Purpose:
    Background worker that manages database lifecycle and coordinates
    enrichment pipeline execution.

Design Decisions:
    - SRP: Worker only handles lifecycle management
    - DIP: Uses PosterRepository for database operations
    - Database operations delegated to repository layer
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

import asyncpg

from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository
from local_pulse.shared.database import DatabasePool
from local_pulse.shared.observability import get_observability_provider
from local_pulse.shared.schema_migrations import (
    run_startup_migrations,
    verify_schema_current,
)

if TYPE_CHECKING:
    from local_pulse.pipeline.enrichment.config import WorkerConfig
    from local_pulse.pipeline.enrichment.job_queue import EnrichmentJobQueue
    from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner
    from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime

logger = logging.getLogger(__name__)

# Database pool configuration constants
DB_POOL_MIN_SIZE = 1
DB_POOL_MAX_SIZE = 5
DB_COMMAND_TIMEOUT_SECONDS = 60
DB_APPLICATION_NAME = "local_pulse_enrichment"
QUEUE_WORKER_SERVICE_NAME = "queue-worker"


def _ensure_observability_initialized(service_name: str) -> None:
    """Initialize observability once for standalone worker usage."""
    obs = get_observability_provider()
    if obs.is_initialized():
        return
    obs.init(service_name=service_name)


class EnrichmentWorker:
    """
    Background worker for poster enrichment lifecycle management.

    Manages database connection pool and provides access to repositories.
    Business logic is delegated to EnrichmentService.
    """

    def __init__(
        self,
        config: WorkerConfig,
        poster_repository: PosterRepository | None = None,
    ) -> None:
        """
        Initialize enrichment worker.

        @param config: WorkerConfig instance
        @type config: WorkerConfig
        @param poster_repository: Optional injected PosterRepository for DI
        @type poster_repository: PosterRepository | None
        """
        self.config = config
        self.db_pool: asyncpg.Pool | None = None
        self._db_pool_manager: DatabasePool | None = None
        self._poster_repository: PosterRepository | None = poster_repository
        self._job_queue: EnrichmentJobQueue | None = None
        self._workflow_runtime: WorkflowRuntime | None = None
        self._workflow_runtime_task: asyncio.Task[None] | None = None
        self.stats: dict[str, Any] = {
            "total_processed": 0,
            "successful": 0,
            "failed": 0,
            "total_processing_time": 0.0,
        }

        logger.info("Enrichment worker initialized")
        logger.info("   Polling interval: %ss", config.polling_interval)
        logger.info("   Batch size: %s", config.batch_size)
        logger.info("   Storage dir: %s", config.storage_dir)

    @property
    def poster_repository(self) -> PosterRepository:
        """
        Get the poster repository instance.

        @return: PosterRepository for poster database operations
        @rtype: PosterRepository
        @raises RuntimeError: If worker not initialized (db_pool is None)
        """
        if self.db_pool is None:
            raise RuntimeError("Worker not initialized - call initialize() first")

        if self._poster_repository is None:
            self._poster_repository = PosterRepository(self.db_pool)

        return self._poster_repository

    async def initialize(self) -> None:
        """Initialize database connection pool."""
        _ensure_observability_initialized(QUEUE_WORKER_SERVICE_NAME)
        logger.info("Connecting to database...")
        self._db_pool_manager = DatabasePool(
            database_url=self.config.database_url,
            min_size=DB_POOL_MIN_SIZE,
            max_size=DB_POOL_MAX_SIZE,
            command_timeout=DB_COMMAND_TIMEOUT_SECONDS,
            application_name=DB_APPLICATION_NAME,
        )
        await self._db_pool_manager.initialize()
        self.db_pool = self._db_pool_manager.pool

        logger.info("Enrichment worker ready")

    async def start_job_queue(self, runner: LocalEnrichmentRunner) -> None:
        """Create and start the Postgres job queue for enrichment dispatch."""
        if self.db_pool is None:
            raise RuntimeError("Worker not initialized - call initialize() first")
        from local_pulse.pipeline.enrichment.job_queue import EnrichmentJobQueue

        self._job_queue = EnrichmentJobQueue(self.db_pool, runner)
        await self._job_queue.start()

    async def start_workflow_runtime(self, runtime: WorkflowRuntime) -> None:
        """Bootstrap the Absurd-backed workflow runtime."""
        if self.db_pool is None:
            raise RuntimeError("Worker not initialized - call initialize() first")
        self._workflow_runtime = runtime
        await self._workflow_runtime.initialize()
        self._workflow_runtime_task = asyncio.create_task(self._workflow_runtime.start_worker())
        self._workflow_runtime_task.add_done_callback(self._on_runtime_task_done)

    @staticmethod
    def _on_runtime_task_done(task: asyncio.Task[None]) -> None:
        """Surface unhandled exceptions from the workflow runtime polling loop."""
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.critical(
                "Workflow runtime task crashed — worker is no longer consuming tasks: %s",
                exc,
                exc_info=exc,
            )

    async def run_startup_migrations(self) -> tuple[str, ...]:
        """Apply repo migrations before the dedicated queue worker begins polling."""
        if self.db_pool is None:
            raise RuntimeError("Worker not initialized - call initialize() first")
        return await run_startup_migrations(
            self.db_pool,
            applied_by=QUEUE_WORKER_SERVICE_NAME,
        )

    async def verify_schema_current(self, *, service_name: str) -> None:
        """Fail fast when the database schema does not match the repo head."""
        if self.db_pool is None:
            raise RuntimeError("Worker not initialized - call initialize() first")
        await verify_schema_current(self.db_pool, service_name=service_name)

    async def shutdown(self) -> None:
        """Cleanup job queue and database connection pool."""
        if self._job_queue is not None:
            await self._job_queue.stop()
            self._job_queue = None
        if self._workflow_runtime is not None:
            self._workflow_runtime.stop_worker()
            if self._workflow_runtime_task is not None:
                try:
                    await self._workflow_runtime_task
                except Exception:
                    logger.warning(
                        "Workflow runtime task ended with error during shutdown", exc_info=True
                    )
                self._workflow_runtime_task = None
            await self._workflow_runtime.close()
            self._workflow_runtime = None
        if self._db_pool_manager:
            await self._db_pool_manager.close()
            self._db_pool_manager = None
        elif self.db_pool:
            await self.db_pool.close()
        self._poster_repository = None
        logger.info("Database connection closed")
