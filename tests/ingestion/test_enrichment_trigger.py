"""Tests for ingestion enrichment trigger behavior."""

from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest

from apps.ingestion.core.enrichment_trigger import EnrichmentTrigger

PUBLISH_TIMEOUT_SECONDS = 3.0
POSTER_ID = "poster-123"
ERROR_MESSAGE = "boom"
PROCESSING_TIME = 1.0


def _build_trigger() -> EnrichmentTrigger:
    return EnrichmentTrigger(
        db_pool=MagicMock(),
        cost_formatter=MagicMock(),
        pubsub_timeout=PUBLISH_TIMEOUT_SECONDS,
    )


def test_publish_to_pubsub_returns_true_on_success() -> None:
    trigger = _build_trigger()

    with patch(
        "apps.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value="message-123",
    ) as mock_publish:
        result = trigger._publish_to_pubsub(POSTER_ID)

    assert result is True
    mock_publish.assert_called_once_with(POSTER_ID, timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


def test_publish_to_pubsub_returns_false_on_failure() -> None:
    trigger = _build_trigger()

    with patch(
        "apps.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value=None,
    ) as mock_publish:
        result = trigger._publish_to_pubsub(POSTER_ID)

    assert result is False
    mock_publish.assert_called_once_with(POSTER_ID, timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


@pytest.mark.asyncio
async def test_run_pulse_compilation_flushes_compile_costs() -> None:
    conn = MagicMock()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    db_pool = MagicMock()
    db_pool.acquire.return_value = AcquireContextManager()

    trigger = EnrichmentTrigger(
        db_pool=db_pool,
        cost_formatter=MagicMock(),
        pubsub_timeout=PUBLISH_TIMEOUT_SECONDS,
    )

    mock_tracker = MagicMock()
    mock_tracker.flush_to_db = AsyncMock()

    compiler_instance = MagicMock()
    compiler_instance.compile = AsyncMock(
        return_value=SimpleNamespace(success=True, processing_time=1.0, error=None)
    )
    compiler_class = MagicMock(return_value=compiler_instance)

    with patch(
        "apps.ingestion.core.enrichment_trigger.get_global_cost_tracker",
        return_value=mock_tracker,
    ):
        result = await trigger._run_pulse_compilation(POSTER_ID, MagicMock(), compiler_class)

    assert result is True
    assert compiler_instance.compile.await_args.kwargs["run_id"] is not None
    mock_tracker.flush_to_db.assert_awaited_once_with(POSTER_ID, ANY, "compile", conn)


def test_use_pubsub_requires_project_and_topic() -> None:
    trigger = _build_trigger()

    with patch("apps.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", None):
        assert trigger._use_pubsub() is False

    with patch("apps.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", "proj"):
        with patch("apps.ingestion.core.enrichment_trigger.settings.enrichment_topic", None):
            assert trigger._use_pubsub() is False

    with patch("apps.ingestion.core.enrichment_trigger.settings.gcp_project_id_raw", "proj"):
        with patch("apps.ingestion.core.enrichment_trigger.settings.enrichment_topic", "topic"):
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
        patch.object(EnrichmentTrigger, "_run_sync_enrichment", new_callable=AsyncMock) as mock_sync,
    ):
        mock_sync.return_value = True
        result = await trigger.trigger(POSTER_ID)

    assert result is True
    mock_sync.assert_awaited_once_with(POSTER_ID)


@pytest.mark.asyncio
async def test_run_sync_enrichment_returns_false_on_pre_failure() -> None:
    trigger = _build_trigger()
    pre_result = SimpleNamespace(success=False, error=ERROR_MESSAGE, processing_time=PROCESSING_TIME)

    class DummyPreProcessor:
        def __init__(self, _db_pool: object, _config: object) -> None:
            return None

        async def process(self, _poster_id: str) -> SimpleNamespace:
            return pre_result

    with (
        patch("apps.enrichment.config.load_config", return_value=MagicMock()),
        patch("apps.enrichment.pre_enrichment.PreEnrichmentProcessor", DummyPreProcessor),
        patch.object(
            EnrichmentTrigger,
            "_mark_poster_failed",
            new_callable=AsyncMock,
        ) as mock_mark_failed,
    ):
        result = await trigger._run_sync_enrichment(POSTER_ID)

    assert result is False
    mock_mark_failed.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_sync_enrichment_handles_exception() -> None:
    trigger = _build_trigger()

    with (
        patch(
            "apps.enrichment.config.load_config",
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
    mock_mark_failed.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_deep_enrichment_returns_false_on_failure() -> None:
    trigger = _build_trigger()
    deep_result = SimpleNamespace(success=False, error=ERROR_MESSAGE, processing_time=PROCESSING_TIME)

    class DummyDeepProcessor:
        def __init__(self, _db_pool: object, _config: object) -> None:
            return None

        async def process(self, _poster_id: str) -> SimpleNamespace:
            return deep_result

    with (
        patch("apps.enrichment.deep_enrichment.DeepEnrichmentProcessor", DummyDeepProcessor),
        patch.object(
            EnrichmentTrigger,
            "_mark_poster_failed",
            new_callable=AsyncMock,
        ) as mock_mark_failed,
    ):
        result = await trigger._run_deep_enrichment(POSTER_ID, MagicMock(), MagicMock())

    assert result is False
    mock_mark_failed.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_deep_enrichment_calls_cost_summary() -> None:
    trigger = _build_trigger()
    deep_result = SimpleNamespace(success=True, error=None, processing_time=PROCESSING_TIME)

    class DummyDeepProcessor:
        def __init__(self, _db_pool: object, _config: object) -> None:
            return None

        async def process(self, _poster_id: str) -> SimpleNamespace:
            return deep_result

    with (
        patch("apps.enrichment.deep_enrichment.DeepEnrichmentProcessor", DummyDeepProcessor),
        patch.object(
            EnrichmentTrigger,
            "_run_pulse_compilation",
            new_callable=AsyncMock,
        ) as mock_compile,
        patch.object(EnrichmentTrigger, "_log_cost_summary", new_callable=AsyncMock) as mock_log,
    ):
        mock_compile.return_value = True
        result = await trigger._run_deep_enrichment(POSTER_ID, MagicMock(), MagicMock())

    assert result is True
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
