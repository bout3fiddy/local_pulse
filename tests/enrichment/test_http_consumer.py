"""Tests for the HTTP-triggered queue consumer drain loop."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from local_pulse.enrichment_worker import http_consumer


def _reset_module_state() -> None:
    """Reset http_consumer module-level state between tests."""
    http_consumer._worker = None
    http_consumer._runtime = None
    http_consumer._drain_task = None
    http_consumer._wake_event = None
    http_consumer._initialized = False
    http_consumer._migrations_done = False


@pytest.fixture(autouse=True)
def _clean_state():
    _reset_module_state()
    yield
    _reset_module_state()


def _make_runtime_mock() -> AsyncMock:
    """Create a mock runtime with async methods."""
    rt = AsyncMock()
    rt.process_batch = AsyncMock(return_value=0)
    return rt


class TestBatchErrorReinitialization:
    """Issue: _ensure_ready() was a no-op after batch errors because
    _initialized remained True.  The fix tears down before reinitializing."""

    @pytest.mark.asyncio
    async def test_teardown_called_on_batch_error(self) -> None:
        mock_runtime = _make_runtime_mock()
        call_count = 0

        async def failing_then_idle() -> int:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("simulated DB failure")
            return 0

        mock_runtime.process_batch.side_effect = failing_then_idle

        teardown_calls = 0

        async def mock_teardown() -> None:
            nonlocal teardown_calls
            teardown_calls += 1
            # Don't actually clear _runtime so the loop can continue.

        async def mock_ensure_ready() -> None:
            pass  # No-op: runtime is already set.

        http_consumer._initialized = True
        http_consumer._runtime = mock_runtime

        with (
            patch.object(http_consumer, "_teardown", side_effect=mock_teardown),
            patch.object(http_consumer, "_ensure_ready", side_effect=mock_ensure_ready),
            patch.object(http_consumer, "DRAIN_IDLE_TIMEOUT", 0),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            await http_consumer._drain_queue()

        assert teardown_calls >= 1, (
            "_teardown was not called after batch error — "
            "_ensure_ready would be a no-op"
        )


class TestBatchErrorBackoff:
    """Issue: the continue after a batch error skipped asyncio.sleep,
    causing a tight spin loop on persistent failures."""

    @pytest.mark.asyncio
    async def test_sleep_after_batch_error(self) -> None:
        mock_runtime = _make_runtime_mock()
        error_count = 0

        async def fail_then_idle() -> int:
            nonlocal error_count
            error_count += 1
            if error_count <= 2:
                raise RuntimeError("persistent failure")
            # Return 0 after errors so the idle timeout exits the loop.
            return 0

        mock_runtime.process_batch.side_effect = fail_then_idle

        sleep_calls: list[float] = []

        async def tracking_sleep(delay: float) -> None:
            sleep_calls.append(delay)

        async def mock_teardown() -> None:
            pass

        async def mock_ensure_ready() -> None:
            pass

        http_consumer._initialized = True
        http_consumer._runtime = mock_runtime

        with (
            patch.object(http_consumer, "_teardown", side_effect=mock_teardown),
            patch.object(http_consumer, "_ensure_ready", side_effect=mock_ensure_ready),
            patch.object(http_consumer, "DRAIN_IDLE_TIMEOUT", 0),
            patch("asyncio.sleep", side_effect=tracking_sleep),
        ):
            await http_consumer._drain_queue()

        # The error handler must have slept (DRAIN_POLL_INTERVAL) at least
        # once per error before continuing the loop.
        error_sleeps = [d for d in sleep_calls if d == http_consumer.DRAIN_POLL_INTERVAL]
        assert len(error_sleeps) >= 2, (
            f"Expected at least 2 sleeps for 2 batch errors, got {len(error_sleeps)}"
        )


class TestWakeRaceOnIdleTimeout:
    """Issue: a /wake arriving after the top-of-loop check but before the
    idle-timeout break was lost, leaving queue work unprocessed."""

    @pytest.mark.asyncio
    async def test_wake_during_idle_timeout_prevents_exit(self) -> None:
        mock_runtime = _make_runtime_mock()
        wake_event = http_consumer._get_wake_event()
        call_count = 0

        async def batch_with_late_wake() -> int:
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                # Simulate /wake arriving just before the idle-timeout check.
                wake_event.set()
            if call_count == 3:
                # After wake was handled, return work to prove we continued.
                return 1
            return 0

        mock_runtime.process_batch.side_effect = batch_with_late_wake

        http_consumer._initialized = True
        http_consumer._runtime = mock_runtime

        with (
            patch.object(http_consumer, "DRAIN_IDLE_TIMEOUT", 0),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            await http_consumer._drain_queue()

        assert call_count >= 3, (
            f"Expected at least 3 batch calls (wake should prevent exit), got {call_count}"
        )
