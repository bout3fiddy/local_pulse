"""Tests for ingestion enrichment trigger behavior."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.ingestion.core.enrichment_trigger import EnrichmentTrigger

POSTER_ID = "poster-123"
ERROR_MESSAGE = "boom"


def _build_trigger() -> EnrichmentTrigger:
    return EnrichmentTrigger(
        db_pool=MagicMock(),
        cost_formatter=MagicMock(),
    )


def test_resolve_execution_policy_returns_queue_or_sync() -> None:
    trigger = _build_trigger()

    with patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=False):
        assert trigger._resolve_execution_policy() == "queue"

    with patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=True):
        assert trigger._resolve_execution_policy() == "sync"


@pytest.mark.asyncio
async def test_trigger_enqueues_job_when_not_local_mode() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=42)

    class AcquireContextManager:
        async def __aenter__(self) -> MagicMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    db_pool = MagicMock()
    db_pool.acquire.return_value = AcquireContextManager()

    trigger = EnrichmentTrigger(
        db_pool=db_pool,
        cost_formatter=MagicMock(),
    )

    with patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=False):
        result = await trigger.trigger(POSTER_ID)

    assert result is True
    conn.fetchval.assert_awaited_once()
    sql_arg = conn.fetchval.await_args.args[0]
    assert "INSERT INTO enrichment_jobs" in sql_arg
    assert conn.fetchval.await_args.args[1] == POSTER_ID


@pytest.mark.asyncio
async def test_trigger_runs_sync_when_local_mode() -> None:
    trigger = _build_trigger()

    with (
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=True),
        patch.object(
            EnrichmentTrigger, "_run_sync_enrichment", new_callable=AsyncMock
        ) as mock_sync,
    ):
        mock_sync.return_value = True
        result = await trigger.trigger(POSTER_ID)

    assert result is True
    mock_sync.assert_awaited_once_with(POSTER_ID)


@pytest.mark.asyncio
async def test_enqueue_job_returns_false_on_db_error() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(side_effect=RuntimeError("db connection failed"))

    class AcquireContextManager:
        async def __aenter__(self) -> MagicMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    db_pool = MagicMock()
    db_pool.acquire.return_value = AcquireContextManager()

    trigger = EnrichmentTrigger(
        db_pool=db_pool,
        cost_formatter=MagicMock(),
    )

    result = await trigger._enqueue_job(POSTER_ID)

    assert result is False


@pytest.mark.asyncio
async def test_run_sync_enrichment_returns_false_on_failure() -> None:
    trigger = _build_trigger()
    failure_result = SimpleNamespace(success=False, final_error=ERROR_MESSAGE)
    runner = MagicMock()
    runner.run = AsyncMock(return_value=failure_result)

    with (
        patch(
            "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
            return_value=runner,
        ),
        patch.object(EnrichmentTrigger, "_log_cost_summary", new_callable=AsyncMock) as mock_log,
    ):
        result = await trigger._run_sync_enrichment(POSTER_ID)

    assert result is False
    runner.run.assert_awaited_once_with(POSTER_ID)
    mock_log.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_sync_enrichment_handles_exception() -> None:
    trigger = _build_trigger()

    with (
        patch(
            "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
            side_effect=RuntimeError(ERROR_MESSAGE),
        ),
        patch.object(
            EnrichmentTrigger,
            "_mark_poster_failed",
            new_callable=AsyncMock,
        ) as mock_mark_failed,
    ):
        result = await trigger._run_sync_enrichment(POSTER_ID)

    assert result is False
    from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

    args = mock_mark_failed.await_args.args
    assert args[0] is PosterRepository
    assert args[1] == POSTER_ID
    assert ERROR_MESSAGE in args[2]


@pytest.mark.asyncio
async def test_run_sync_enrichment_calls_cost_summary_on_success() -> None:
    trigger = _build_trigger()
    success_result = SimpleNamespace(success=True, final_error=None)
    runner = MagicMock()
    runner.run = AsyncMock(return_value=success_result)

    with (
        patch(
            "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
            return_value=runner,
        ),
        patch.object(EnrichmentTrigger, "_log_cost_summary", new_callable=AsyncMock) as mock_log,
    ):
        result = await trigger._run_sync_enrichment(POSTER_ID)

    assert result is True
    runner.run.assert_awaited_once_with(POSTER_ID)
    mock_log.assert_awaited_once_with(POSTER_ID)


@pytest.mark.asyncio
async def test_log_cost_summary_handles_empty_rows() -> None:
    conn = MagicMock()
    conn.fetch = AsyncMock(return_value=[])

    class AcquireContextManager:
        async def __aenter__(self) -> MagicMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    db_pool = MagicMock()
    db_pool.acquire.return_value = AcquireContextManager()

    trigger = EnrichmentTrigger(
        db_pool=db_pool,
        cost_formatter=MagicMock(),
    )

    await trigger._log_cost_summary(POSTER_ID)


@pytest.mark.asyncio
async def test_log_cost_summary_handles_exception() -> None:
    conn = MagicMock()
    conn.fetch = AsyncMock(side_effect=RuntimeError(ERROR_MESSAGE))

    class AcquireContextManager:
        async def __aenter__(self) -> MagicMock:
            return conn

        async def __aexit__(
            self, exc_type: object | None, exc: BaseException | None, tb: object | None
        ) -> bool:
            return False

    db_pool = MagicMock()
    db_pool.acquire.return_value = AcquireContextManager()

    trigger = EnrichmentTrigger(
        db_pool=db_pool,
        cost_formatter=MagicMock(),
    )

    await trigger._log_cost_summary(POSTER_ID)
