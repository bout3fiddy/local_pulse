"""Tests for the Postgres-backed enrichment job queue."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from local_pulse.pipeline.enrichment.job_queue import (
    EnrichmentJobQueue,
    _BACKOFF_CAP_SECONDS,
    _SQL_MARK_COMPLETED,
    _SQL_MARK_FAILED,
    _SQL_POLL_AND_CLAIM,
    _SQL_RESCHEDULE,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pool() -> AsyncMock:
    pool = AsyncMock()
    pool.fetch = AsyncMock(return_value=[])
    pool.execute = AsyncMock()
    return pool


def _make_runner(*, success: bool = True, error: str | None = None) -> MagicMock:
    runner = MagicMock()
    result = MagicMock()
    result.success = success
    result.final_error = error
    runner.run = AsyncMock(return_value=result)
    return runner


def _make_job(
    *,
    attempts: int = 1,
    max_retries: int = 3,
    poster_id: str | None = None,
):
    """Return a dict-like record mimicking asyncpg.Record."""
    return {
        "id": uuid4(),
        "poster_id": poster_id or str(uuid4()),
        "attempts": attempts,
        "max_retries": max_retries,
    }


# ===========================================================================
# poll_and_claim
# ===========================================================================


class TestPollAndClaim:
    """Tests for the poll-and-claim SQL path."""

    @pytest.mark.asyncio
    async def test_poll_and_claim_returns_pending_jobs(self) -> None:
        """Verify poll uses FOR UPDATE SKIP LOCKED and correct LIMIT."""
        pool = _make_pool()
        runner = _make_runner()
        queue = EnrichmentJobQueue(pool, runner, max_concurrent=4)

        await queue._poll_and_claim(3)

        pool.fetch.assert_called_once_with(_SQL_POLL_AND_CLAIM, 3)

    @pytest.mark.asyncio
    async def test_poll_and_claim_sql_contains_skip_locked(self) -> None:
        """The claim query must use FOR UPDATE SKIP LOCKED."""
        assert "FOR UPDATE SKIP LOCKED" in _SQL_POLL_AND_CLAIM


# ===========================================================================
# process_job – success
# ===========================================================================


class TestProcessJobSuccess:
    """Tests for successful job processing."""

    @pytest.mark.asyncio
    async def test_marks_completed_on_success(self) -> None:
        pool = _make_pool()
        runner = _make_runner(success=True)
        queue = EnrichmentJobQueue(pool, runner)
        job = _make_job()

        await queue._process_job(job["id"], job["poster_id"], job["attempts"], job["max_retries"])

        runner.run.assert_awaited_once_with(job["poster_id"])
        pool.execute.assert_awaited_once_with(_SQL_MARK_COMPLETED, job["id"])


# ===========================================================================
# process_job – failure with retries remaining
# ===========================================================================


class TestProcessJobRetry:
    """Tests for job failure when retries remain."""

    @pytest.mark.asyncio
    async def test_reschedules_on_failure_under_max(self) -> None:
        pool = _make_pool()
        runner = _make_runner(success=False, error="stage failed")
        queue = EnrichmentJobQueue(pool, runner)
        job = _make_job(attempts=1, max_retries=3)

        await queue._process_job(job["id"], job["poster_id"], job["attempts"], job["max_retries"])

        pool.execute.assert_awaited_once()
        call_args = pool.execute.call_args
        assert call_args[0][0] == _SQL_RESCHEDULE
        # backoff = min(2^1, 300) = 2
        assert call_args[0][1] == 2.0
        assert call_args[0][2] == "stage failed"
        assert call_args[0][3] == job["id"]

    @pytest.mark.asyncio
    async def test_reschedules_on_exception(self) -> None:
        pool = _make_pool()
        runner = MagicMock()
        runner.run = AsyncMock(side_effect=RuntimeError("boom"))
        queue = EnrichmentJobQueue(pool, runner)
        job = _make_job(attempts=2, max_retries=3)

        await queue._process_job(job["id"], job["poster_id"], job["attempts"], job["max_retries"])

        pool.execute.assert_awaited_once()
        call_args = pool.execute.call_args
        assert call_args[0][0] == _SQL_RESCHEDULE
        assert "RuntimeError: boom" in call_args[0][2]


# ===========================================================================
# process_job – permanent failure
# ===========================================================================


class TestProcessJobPermanentFailure:
    """Tests for job failure at max retries."""

    @pytest.mark.asyncio
    async def test_marks_failed_at_max_retries(self) -> None:
        pool = _make_pool()
        runner = _make_runner(success=False, error="fatal")
        queue = EnrichmentJobQueue(pool, runner)
        job = _make_job(attempts=3, max_retries=3)

        await queue._process_job(job["id"], job["poster_id"], job["attempts"], job["max_retries"])

        pool.execute.assert_awaited_once()
        call_args = pool.execute.call_args
        assert call_args[0][0] == _SQL_MARK_FAILED
        assert call_args[0][1] == "fatal"
        assert call_args[0][2] == job["id"]


# ===========================================================================
# Exponential backoff
# ===========================================================================


class TestExponentialBackoff:
    """Tests for backoff calculation."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("attempts", "expected_backoff"),
        [
            (1, 2.0),    # 2^1
            (2, 4.0),    # 2^2
            (3, 8.0),    # 2^3
            (5, 32.0),   # 2^5
            (9, 300.0),  # 2^9 = 512 -> capped at 300
            (20, 300.0), # capped
        ],
    )
    async def test_backoff_values(self, attempts: int, expected_backoff: float) -> None:
        pool = _make_pool()
        runner = _make_runner(success=False, error="err")
        queue = EnrichmentJobQueue(pool, runner)
        job = _make_job(attempts=attempts, max_retries=attempts + 1)

        await queue._process_job(job["id"], job["poster_id"], job["attempts"], job["max_retries"])

        call_args = pool.execute.call_args
        assert call_args[0][1] == expected_backoff

    def test_backoff_cap_constant(self) -> None:
        assert _BACKOFF_CAP_SECONDS == 300


# ===========================================================================
# Semaphore concurrency
# ===========================================================================


class TestSemaphoreConcurrency:
    """Tests for concurrency limiting."""

    @pytest.mark.asyncio
    async def test_semaphore_limits_concurrency(self) -> None:
        """No more than max_concurrent tasks should run simultaneously."""
        pool = _make_pool()
        max_concurrent = 2
        concurrency_log: list[int] = []
        current = 0

        async def slow_run(poster_id: str):
            nonlocal current
            current += 1
            concurrency_log.append(current)
            await asyncio.sleep(0.05)
            current -= 1
            result = MagicMock()
            result.success = True
            result.final_error = None
            return result

        runner = MagicMock()
        runner.run = AsyncMock(side_effect=slow_run)
        queue = EnrichmentJobQueue(pool, runner, max_concurrent=max_concurrent)

        jobs = [_make_job() for _ in range(4)]
        tasks = [
            asyncio.create_task(
                queue._guarded_process(j["id"], j["poster_id"], j["attempts"], j["max_retries"])
            )
            for j in jobs
        ]
        await asyncio.gather(*tasks)

        assert max(concurrency_log) <= max_concurrent


# ===========================================================================
# Lifecycle (start / stop)
# ===========================================================================


class TestLifecycle:
    """Tests for start() and stop()."""

    @pytest.mark.asyncio
    async def test_start_creates_loop_task(self) -> None:
        pool = _make_pool()
        runner = _make_runner()
        queue = EnrichmentJobQueue(pool, runner, poll_interval=0.05)

        await queue.start()
        assert queue._loop_task is not None
        assert not queue._loop_task.done()

        await queue.stop()
        assert queue._loop_task is None

    @pytest.mark.asyncio
    async def test_start_is_idempotent(self) -> None:
        pool = _make_pool()
        runner = _make_runner()
        queue = EnrichmentJobQueue(pool, runner, poll_interval=0.05)

        await queue.start()
        task1 = queue._loop_task
        await queue.start()  # should be no-op
        assert queue._loop_task is task1

        await queue.stop()

    @pytest.mark.asyncio
    async def test_stop_awaits_inflight_tasks(self) -> None:
        """Verify stop() waits for all in-flight processing tasks."""
        pool = _make_pool()
        completed_jobs: list[str] = []

        async def slow_run(poster_id: str):
            await asyncio.sleep(0.05)
            completed_jobs.append(poster_id)
            result = MagicMock()
            result.success = True
            result.final_error = None
            return result

        runner = MagicMock()
        runner.run = AsyncMock(side_effect=slow_run)
        queue = EnrichmentJobQueue(pool, runner, max_concurrent=2, poll_interval=0.01)

        # Manually add tasks to simulate in-flight work
        jobs = [_make_job() for _ in range(3)]
        for j in jobs:
            task = asyncio.create_task(
                queue._guarded_process(j["id"], j["poster_id"], j["attempts"], j["max_retries"])
            )
            queue._tasks.add(task)
            task.add_done_callback(queue._tasks.discard)

        await queue.stop()

        # All 3 jobs should have completed before stop returned
        assert len(completed_jobs) == 3

    @pytest.mark.asyncio
    async def test_stop_without_start_does_not_error(self) -> None:
        pool = _make_pool()
        runner = _make_runner()
        queue = EnrichmentJobQueue(pool, runner)

        await queue.stop()  # should not raise


# ===========================================================================
# Worker integration
# ===========================================================================


class TestWorkerIntegration:
    """Tests for EnrichmentWorker <-> job queue integration."""

    @pytest.mark.asyncio
    async def test_worker_shutdown_stops_job_queue(self) -> None:
        """Verify worker.shutdown() stops the job queue before closing pool."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        mock_db_pool_mgr = MagicMock()
        mock_db_pool_mgr.close = AsyncMock()
        worker._db_pool_manager = mock_db_pool_mgr

        mock_queue = MagicMock()
        mock_queue.stop = AsyncMock()
        worker._job_queue = mock_queue

        await worker.shutdown()

        mock_queue.stop.assert_awaited_once()
        mock_db_pool_mgr.close.assert_awaited_once()
        assert worker._job_queue is None

    @pytest.mark.asyncio
    async def test_start_job_queue_creates_and_starts(self) -> None:
        """Verify start_job_queue() owns construction and startup."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        worker.db_pool = MagicMock()

        mock_queue_cls = MagicMock()
        mock_queue_instance = MagicMock()
        mock_queue_instance.start = AsyncMock()
        mock_queue_cls.return_value = mock_queue_instance

        with patch(
            "local_pulse.pipeline.enrichment.job_queue.EnrichmentJobQueue",
            mock_queue_cls,
        ):
            runner = _make_runner()
            await worker.start_job_queue(runner)

        mock_queue_cls.assert_called_once_with(worker.db_pool, runner)
        mock_queue_instance.start.assert_awaited_once()
        assert worker._job_queue is mock_queue_instance

    @pytest.mark.asyncio
    async def test_start_job_queue_raises_when_not_initialized(self) -> None:
        """Verify start_job_queue() raises if worker not initialized."""
        from local_pulse.enrichment_worker.worker import EnrichmentWorker

        mock_config = MagicMock()
        mock_config.database_url = (
            "postgresql://test:test@localhost:5432/test"  # pragma: allowlist secret
        )
        mock_config.polling_interval = 10
        mock_config.batch_size = 5
        mock_config.storage_dir = "/tmp/storage"

        worker = EnrichmentWorker(config=mock_config)
        assert worker.db_pool is None

        with pytest.raises(RuntimeError, match="Worker not initialized"):
            await worker.start_job_queue(_make_runner())
