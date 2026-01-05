"""Tests for ingestion enrichment trigger behavior."""

from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest

from apps.ingestion.core.enrichment_trigger import EnrichmentTrigger

PUBLISH_TIMEOUT_SECONDS = 3.0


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
        result = trigger._publish_to_pubsub("poster-123")

    assert result is True
    mock_publish.assert_called_once_with("poster-123", timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


def test_publish_to_pubsub_returns_false_on_failure() -> None:
    trigger = _build_trigger()

    with patch(
        "apps.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value=None,
    ) as mock_publish:
        result = trigger._publish_to_pubsub("poster-999")

    assert result is False
    mock_publish.assert_called_once_with("poster-999", timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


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
        result = await trigger._run_pulse_compilation("poster-1", MagicMock(), compiler_class)

    assert result is True
    assert compiler_instance.compile.await_args.kwargs["run_id"] is not None
    mock_tracker.flush_to_db.assert_awaited_once_with("poster-1", ANY, "compile", conn)
