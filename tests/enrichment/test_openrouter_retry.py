"""Tests for OpenRouter retry and backoff logic."""


from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.integrations.openrouter import client as openrouter_module
from local_pulse.integrations.openrouter.client import OpenRouterClient, RETRYABLE_STATUS_CODES
from local_pulse.shared.constants import HTTP_OK

API_KEY = "test-key"
MODEL_NAME = "test-model"
BACKOFF_BASE_SECONDS = 1.0
BACKOFF_MAX_SECONDS = 5.0
ZERO_SECONDS = 0.0
ATTEMPT_THREE = 3
ATTEMPT_ZERO = 0
FIXED_JITTER = 0.0
SLEEP_SECONDS = 2.5
RETRY_REASON = "server error"
TRACKER_SENTINEL = object()


def _make_client(*, base_seconds: float, max_seconds: float) -> OpenRouterClient:
    return OpenRouterClient(
        api_key=API_KEY,
        model=MODEL_NAME,
        retry_backoff_base_seconds=base_seconds,
        retry_backoff_max_seconds=max_seconds,
        max_retries=1,
    )


def test_should_retry_status_codes() -> None:
    client = _make_client(base_seconds=BACKOFF_BASE_SECONDS, max_seconds=BACKOFF_MAX_SECONDS)

    retry_status = next(iter(RETRYABLE_STATUS_CODES))

    assert client._should_retry_status(retry_status) is True
    assert client._should_retry_status(HTTP_OK) is False


def test_compute_backoff_seconds_caps_at_max(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client(base_seconds=BACKOFF_BASE_SECONDS, max_seconds=BACKOFF_MAX_SECONDS)

    monkeypatch.setattr(openrouter_module._SYSTEM_RANDOM, "uniform", lambda *_args: FIXED_JITTER)

    delay = client._compute_backoff_seconds(ATTEMPT_THREE)

    assert delay == BACKOFF_MAX_SECONDS


def test_sleep_with_backoff_skips_when_delay_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client(base_seconds=ZERO_SECONDS, max_seconds=ZERO_SECONDS)

    sleep_mock = MagicMock()
    monkeypatch.setattr(openrouter_module.time, "sleep", sleep_mock)

    client._sleep_with_backoff(ATTEMPT_ZERO, RETRY_REASON)

    sleep_mock.assert_not_called()


def test_sleep_with_backoff_calls_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client(base_seconds=BACKOFF_BASE_SECONDS, max_seconds=BACKOFF_MAX_SECONDS)

    monkeypatch.setattr(client, "_compute_backoff_seconds", lambda _attempt: SLEEP_SECONDS)
    sleep_mock = MagicMock()
    monkeypatch.setattr(openrouter_module.time, "sleep", sleep_mock)

    client._sleep_with_backoff(ATTEMPT_ZERO, RETRY_REASON)

    sleep_mock.assert_called_once_with(SLEEP_SECONDS)


def test_cost_tracker_uses_injected_tracker() -> None:
    tracker = MagicMock()
    client = OpenRouterClient(
        api_key=API_KEY,
        model=MODEL_NAME,
        cost_tracker=tracker,
    )

    assert client.cost_tracker is tracker


def test_cost_tracker_resolves_global_when_not_injected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "local_pulse.pipeline.metrics.cost_calculator.get_global_cost_tracker",
        lambda: TRACKER_SENTINEL,
    )
    client = _make_client(base_seconds=BACKOFF_BASE_SECONDS, max_seconds=BACKOFF_MAX_SECONDS)

    assert client.cost_tracker is TRACKER_SENTINEL


@pytest.mark.asyncio
async def test_sleep_with_backoff_async_skips_when_delay_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client(base_seconds=BACKOFF_BASE_SECONDS, max_seconds=BACKOFF_MAX_SECONDS)

    monkeypatch.setattr(client, "_compute_backoff_seconds", lambda _attempt: ZERO_SECONDS)
    sleep_mock = AsyncMock()
    monkeypatch.setattr(openrouter_module.asyncio, "sleep", sleep_mock)

    await client._sleep_with_backoff_async(ATTEMPT_ZERO, RETRY_REASON)

    sleep_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_sleep_with_backoff_async_calls_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client(base_seconds=BACKOFF_BASE_SECONDS, max_seconds=BACKOFF_MAX_SECONDS)

    monkeypatch.setattr(client, "_compute_backoff_seconds", lambda _attempt: SLEEP_SECONDS)
    sleep_mock = AsyncMock()
    monkeypatch.setattr(openrouter_module.asyncio, "sleep", sleep_mock)

    await client._sleep_with_backoff_async(ATTEMPT_ZERO, RETRY_REASON)

    sleep_mock.assert_awaited_once_with(SLEEP_SECONDS)
