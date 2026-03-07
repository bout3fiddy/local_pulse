"""
Postgres-backed enrichment job queue.

Uses ``FOR UPDATE SKIP LOCKED`` for atomic job claiming and an
asyncio poll loop gated by a semaphore for concurrency control.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    import asyncpg

    from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner

logger = logging.getLogger(__name__)

# -- SQL constants -----------------------------------------------------------

_SQL_POLL_AND_CLAIM = """\
UPDATE enrichment_jobs
SET status = 'running',
    started_at = NOW(),
    updated_at = NOW(),
    attempts = attempts + 1
WHERE id IN (
    SELECT id FROM enrichment_jobs
    WHERE status = 'pending' AND scheduled_at <= NOW()
    ORDER BY scheduled_at ASC
    LIMIT $1
    FOR UPDATE SKIP LOCKED
)
RETURNING id, poster_id, attempts, max_retries
"""

_SQL_MARK_COMPLETED = """\
UPDATE enrichment_jobs
SET status = 'completed', completed_at = NOW(), updated_at = NOW()
WHERE id = $1
"""

_SQL_RESCHEDULE = """\
UPDATE enrichment_jobs
SET status = 'pending',
    scheduled_at = NOW() + make_interval(secs => $1),
    last_error = $2,
    updated_at = NOW()
WHERE id = $3
"""

_SQL_MARK_FAILED = """\
UPDATE enrichment_jobs
SET status = 'failed', last_error = $1, updated_at = NOW()
WHERE id = $2
"""

_SQL_REQUEUE_RUNNING = """\
UPDATE enrichment_jobs
SET status = 'pending',
    scheduled_at = NOW(),
    started_at = NULL,
    updated_at = NOW(),
    last_error = COALESCE(last_error, 'Recovered after worker restart')
WHERE status = 'running'
"""

SQL_ENQUEUE = """\
INSERT INTO enrichment_jobs (poster_id) VALUES ($1) RETURNING id
"""

# Max backoff cap in seconds (5 minutes).
_BACKOFF_CAP_SECONDS = 300


class EnrichmentJobQueue:
    """Polls ``enrichment_jobs`` and dispatches work to *LocalEnrichmentRunner*."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        runner: LocalEnrichmentRunner,
        *,
        max_concurrent: int = 2,
        poll_interval: float = 2.0,
    ) -> None:
        self._pool = pool
        self._runner = runner
        self._max_concurrent = max_concurrent
        self._poll_interval = poll_interval

        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._running = False
        self._tasks: set[asyncio.Task[None]] = set()
        self._loop_task: asyncio.Task[None] | None = None

    # -- public lifecycle ----------------------------------------------------

    async def start(self) -> None:
        """Begin the background poll loop."""
        if self._running:
            return
        await self._recover_running_jobs()
        self._running = True
        self._loop_task = asyncio.create_task(self._run_loop())
        logger.info(
            "Job queue started (concurrency=%d, poll=%.1fs)",
            self._max_concurrent,
            self._poll_interval,
        )

    async def stop(self) -> None:
        """Signal the loop to stop and await all in-flight tasks."""
        self._running = False
        if self._loop_task is not None:
            self._loop_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._loop_task
            self._loop_task = None
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        logger.info("Job queue stopped")

    # -- internal loop -------------------------------------------------------

    async def _run_loop(self) -> None:
        while self._running:
            try:
                available = self._max_concurrent - len(self._tasks)
                if available > 0:
                    jobs = await self._poll_and_claim(available)
                    for job in jobs:
                        task = asyncio.create_task(
                            self._guarded_process(
                                job["id"],
                                str(job["poster_id"]),
                                job["attempts"],
                                job["max_retries"],
                            )
                        )
                        self._tasks.add(task)
                        task.add_done_callback(self._tasks.discard)
                    if jobs:
                        continue  # drain immediately under load
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Error in job queue poll loop")
            await asyncio.sleep(self._poll_interval)

    async def _recover_running_jobs(self) -> None:
        """Return stranded running jobs to the pending queue when a worker restarts."""
        requeued = await self._pool.execute(_SQL_REQUEUE_RUNNING)
        logger.info("Recovered stranded enrichment jobs: %s", requeued)

    async def _guarded_process(
        self,
        job_id: UUID,
        poster_id: str,
        attempts: int,
        max_retries: int,
    ) -> None:
        async with self._semaphore:
            await self._process_job(job_id, poster_id, attempts, max_retries)

    # -- claim & process -----------------------------------------------------

    async def _poll_and_claim(self, limit: int) -> list[asyncpg.Record]:
        return await self._pool.fetch(_SQL_POLL_AND_CLAIM, limit)

    async def _process_job(
        self,
        job_id: UUID,
        poster_id: str,
        attempts: int,
        max_retries: int,
    ) -> None:
        logger.info("Processing job %s for poster %s (attempt %d)", job_id, poster_id, attempts)
        try:
            result = await self._runner.run(poster_id)
            if result.success:
                await self._pool.execute(_SQL_MARK_COMPLETED, job_id)
                logger.info("Job %s completed for poster %s", job_id, poster_id)
            else:
                error_msg = result.final_error or "enrichment pipeline returned failure"
                await self._handle_failure(job_id, poster_id, attempts, max_retries, error_msg)
        except Exception as exc:
            error_msg = f"{type(exc).__name__}: {exc}"
            await self._handle_failure(job_id, poster_id, attempts, max_retries, error_msg)

    async def _handle_failure(
        self,
        job_id: UUID,
        poster_id: str,
        attempts: int,
        max_retries: int,
        error_msg: str,
    ) -> None:
        if attempts < max_retries:
            backoff = min(2**attempts, _BACKOFF_CAP_SECONDS)
            await self._pool.execute(_SQL_RESCHEDULE, float(backoff), error_msg, job_id)
            logger.warning(
                "Job %s for poster %s failed (attempt %d/%d), retry in %ds: %s",
                job_id,
                poster_id,
                attempts,
                max_retries,
                backoff,
                error_msg,
            )
        else:
            await self._pool.execute(_SQL_MARK_FAILED, error_msg, job_id)
            logger.error(
                "Job %s for poster %s permanently failed after %d attempts: %s",
                job_id,
                poster_id,
                attempts,
                error_msg,
            )
