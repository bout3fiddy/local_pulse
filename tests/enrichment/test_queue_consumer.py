from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_run_queue_consumer_initializes_migrates_and_starts_workflow_runtime() -> None:
    from local_pulse.enrichment_worker import queue_consumer

    stop_event = MagicMock()
    stop_event.wait = AsyncMock(return_value=None)

    dummy_worker = MagicMock()
    dummy_worker.initialize = AsyncMock()
    dummy_worker.run_startup_migrations = AsyncMock(return_value=("0001.sql",))
    dummy_worker.start_workflow_runtime = AsyncMock()
    dummy_worker.shutdown = AsyncMock()
    dummy_worker.db_pool = MagicMock()
    dummy_worker.config = MagicMock()
    runner = MagicMock()
    runner.runtime = MagicMock()

    with (
        patch.object(queue_consumer, "load_config", return_value=MagicMock()),
        patch.object(queue_consumer, "EnrichmentWorker", return_value=dummy_worker),
        patch.object(queue_consumer, "LocalEnrichmentRunner", return_value=runner),
    ):
        await queue_consumer.run_queue_consumer(stop_event=stop_event)

    dummy_worker.initialize.assert_awaited_once()
    dummy_worker.run_startup_migrations.assert_awaited_once()
    dummy_worker.start_workflow_runtime.assert_awaited_once_with(runner.runtime)
    dummy_worker.shutdown.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_queue_consumer_shuts_down_when_migrations_fail() -> None:
    from local_pulse.enrichment_worker import queue_consumer

    stop_event = MagicMock()
    stop_event.wait = AsyncMock()

    dummy_worker = MagicMock()
    dummy_worker.initialize = AsyncMock()
    dummy_worker.run_startup_migrations = AsyncMock(side_effect=RuntimeError("boom"))
    dummy_worker.shutdown = AsyncMock()

    with (
        patch.object(queue_consumer, "load_config", return_value=MagicMock()),
        patch.object(queue_consumer, "EnrichmentWorker", return_value=dummy_worker),
    ):
        with pytest.raises(RuntimeError, match="boom"):
            await queue_consumer.run_queue_consumer(stop_event=stop_event)

    dummy_worker.shutdown.assert_awaited_once()
