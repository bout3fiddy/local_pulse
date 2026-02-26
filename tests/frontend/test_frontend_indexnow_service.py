"""Tests for frontend IndexNow helpers."""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from local_pulse.public_runtime.services.indexnow_service import _submit_with_retries
from local_pulse.public_runtime.services.indexnow_service import (
    INDEXNOW_DEFAULT_ENDPOINT,
    _resolve_indexnow_config,
    _retry_delay_seconds,
)


@pytest.mark.asyncio
async def test_submit_with_retries_reuses_single_http_client() -> None:
    request = httpx.Request("POST", "https://api.indexnow.org/indexnow")
    success_response = httpx.Response(200, request=request)

    client = MagicMock()
    client.post = AsyncMock(side_effect=[RuntimeError("temporary failure"), success_response])
    client_context = AsyncMock()
    client_context.__aenter__.return_value = client
    client_context.__aexit__.return_value = None
    async_client_ctor = MagicMock(return_value=client_context)

    with (
        patch("local_pulse.public_runtime.services.indexnow_service.get_indexnow_key", return_value="test-key"),
        patch("local_pulse.public_runtime.services.indexnow_service._get_site_host", return_value="example.com"),
        patch(
            "local_pulse.public_runtime.services.indexnow_service.get_indexnow_key_location_url",
            return_value="https://example.com/indexnow-key.txt",
        ),
        patch("local_pulse.public_runtime.services.indexnow_service._read_float_env", return_value=1.0),
        patch("local_pulse.public_runtime.services.indexnow_service._read_int_env", return_value=2),
        patch("local_pulse.public_runtime.services.indexnow_service.httpx.AsyncClient", async_client_ctor),
        patch("local_pulse.public_runtime.services.indexnow_service.asyncio.sleep", new=AsyncMock()) as sleep_mock,
    ):
        await _submit_with_retries(["https://example.com/events/e/test/"])

    assert async_client_ctor.call_count == 1
    assert client.post.await_count == 2
    sleep_mock.assert_awaited_once_with(1)


def test_resolve_indexnow_config_defaults_blank_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INDEXNOW_ENDPOINT", "   ")
    with (
        patch("local_pulse.public_runtime.services.indexnow_service.get_indexnow_key", return_value="test-key"),
        patch("local_pulse.public_runtime.services.indexnow_service._get_site_host", return_value="example.com"),
        patch(
            "local_pulse.public_runtime.services.indexnow_service.get_indexnow_key_location_url",
            return_value="https://example.com/indexnow-key.txt",
        ),
        patch("local_pulse.public_runtime.services.indexnow_service._read_float_env", return_value=1.0),
        patch("local_pulse.public_runtime.services.indexnow_service._read_int_env", return_value=2),
    ):
        config = _resolve_indexnow_config()

    assert config is not None
    assert config.endpoint == INDEXNOW_DEFAULT_ENDPOINT
    assert config.max_retries == 2
    assert config.timeout_seconds == 1.0


def test_retry_delay_seconds_caps_backoff() -> None:
    assert _retry_delay_seconds(1) == 1
    assert _retry_delay_seconds(2) == 2
    assert _retry_delay_seconds(3) == 4
    assert _retry_delay_seconds(4) == 4
