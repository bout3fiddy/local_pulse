"""Tests for ingestion enrichment trigger behavior."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.ingestion.core.enrichment_trigger import EnrichmentTrigger

PUBLISH_TIMEOUT_SECONDS = 3.0
POSTER_ID = "poster-123"
ERROR_MESSAGE = "boom"


def _build_trigger() -> EnrichmentTrigger:
    return EnrichmentTrigger(
        db_pool=MagicMock(),
        cost_formatter=MagicMock(),
        pubsub_timeout=PUBLISH_TIMEOUT_SECONDS,
    )


def test_publish_to_pubsub_returns_true_on_success() -> None:
    trigger = _build_trigger()

    with patch(
        "local_pulse.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value="message-123",
    ) as mock_publish:
        result = trigger._publish_to_pubsub(POSTER_ID)

    assert result is True
    mock_publish.assert_called_once_with(POSTER_ID, timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


def test_publish_to_pubsub_returns_false_on_failure() -> None:
    trigger = _build_trigger()

    with patch(
        "local_pulse.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value=None,
    ) as mock_publish:
        result = trigger._publish_to_pubsub(POSTER_ID)

    assert result is False
    mock_publish.assert_called_once_with(POSTER_ID, timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


def test_use_pubsub_requires_project_and_topic() -> None:
    trigger = _build_trigger()

    with (
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=True),
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", new="proj"),
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.enrichment_topic", new="topic"),
    ):
        assert trigger._use_pubsub() is False

    with patch("local_pulse.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", new=None):
        assert trigger._use_pubsub() is False

    with (
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", new="proj"),
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.enrichment_topic", new=None),
    ):
        assert trigger._use_pubsub() is False

    with (
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=False),
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", new="proj"),
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.enrichment_topic", new="topic"),
    ):
        assert trigger._use_pubsub() is True


@pytest.mark.asyncio
async def test_trigger_uses_pubsub_branch() -> None:
    trigger = _build_trigger()

    with (
        patch.object(EnrichmentTrigger, "_use_pubsub", return_value=True),
        patch.object(EnrichmentTrigger, "_publish_to_pubsub", return_value=True) as mock_publish,
    ):
        result = await trigger.trigger(POSTER_ID)

    assert result is True
    mock_publish.assert_called_once_with(POSTER_ID)


@pytest.mark.asyncio
async def test_trigger_runs_sync_branch() -> None:
    trigger = _build_trigger()

    with (
        patch.object(EnrichmentTrigger, "_use_pubsub", return_value=False),
        patch.object(
            EnrichmentTrigger, "_run_sync_enrichment", new_callable=AsyncMock
        ) as mock_sync,
    ):
        mock_sync.return_value = True
        result = await trigger.trigger(POSTER_ID)

    assert result is True
    mock_sync.assert_awaited_once_with(POSTER_ID)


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
        pubsub_timeout=PUBLISH_TIMEOUT_SECONDS,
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
        pubsub_timeout=PUBLISH_TIMEOUT_SECONDS,
    )

    await trigger._log_cost_summary(POSTER_ID)
