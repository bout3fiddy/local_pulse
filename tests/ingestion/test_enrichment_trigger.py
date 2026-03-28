"""Tests for ingestion enrichment trigger behavior."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.ingestion.core.enrichment_trigger import EnrichmentTrigger

POSTER_ID = "poster-123"
ERROR_MESSAGE = "boom"


def _build_trigger() -> EnrichmentTrigger:
    return EnrichmentTrigger(db_pool=MagicMock())


def test_resolve_execution_policy_returns_spawn_or_sync() -> None:
    trigger = _build_trigger()

    with patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=False):
        assert trigger._resolve_execution_policy() == "spawn"

    with patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=True):
        assert trigger._resolve_execution_policy() == "sync"


@pytest.mark.asyncio
async def test_trigger_spawns_workflow_when_not_local_mode() -> None:
    trigger = _build_trigger()
    runner = MagicMock()
    runner.spawn = AsyncMock(return_value={"task_id": "task-1", "lineage_id": "lineage-1"})
    runner.runtime.close = AsyncMock()

    with (
        patch("local_pulse.ingestion.core.enrichment_trigger.settings.local_mode", new=False),
        patch(
            "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
            return_value=runner,
        ),
    ):
        result = await trigger.trigger(POSTER_ID)

    assert result is True
    runner.spawn.assert_awaited_once_with(POSTER_ID, reason="ingestion_trigger")


@pytest.mark.asyncio
async def test_spawn_task_returns_false_on_error() -> None:
    trigger = _build_trigger()
    runner = MagicMock()
    runner.spawn = AsyncMock(side_effect=RuntimeError("db connection failed"))
    runner.runtime.close = AsyncMock()

    with patch(
        "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
        return_value=runner,
    ):
        result = await trigger._spawn_task(POSTER_ID)

    assert result is False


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
async def test_run_sync_enrichment_returns_false_on_failure() -> None:
    trigger = _build_trigger()
    failure_result = SimpleNamespace(success=False, final_error=ERROR_MESSAGE)
    runner = MagicMock()
    runner.run = AsyncMock(return_value=failure_result)
    runner.runtime.close = AsyncMock()

    with patch(
        "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
        return_value=runner,
    ):
        result = await trigger._run_sync_enrichment(POSTER_ID)

    assert result is False
    runner.run.assert_awaited_once_with(POSTER_ID)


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
async def test_run_sync_enrichment_returns_true_on_success() -> None:
    trigger = _build_trigger()
    success_result = SimpleNamespace(success=True, final_error=None)
    runner = MagicMock()
    runner.run = AsyncMock(return_value=success_result)
    runner.runtime.close = AsyncMock()

    with patch(
        "local_pulse.pipeline.enrichment.local_runner.build_default_runner",
        return_value=runner,
    ):
        result = await trigger._run_sync_enrichment(POSTER_ID)

    assert result is True
    runner.run.assert_awaited_once_with(POSTER_ID)
