"""Tests for SoundCloudTokenManager shared OAuth token behavior."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest

from local_pulse.pipeline.enrichment.extractors.soundcloud_errors import (
    SoundCloudConfigurationError,
    SoundCloudRequestError,
    SoundCloudResponseError,
)
from local_pulse.pipeline.enrichment.extractors.soundcloud_token_manager import SoundCloudTokenManager

VALID_CLIENT_ID = "soundcloud-client-id"
VALID_CLIENT_SECRET = "soundcloud-client-secret"
TOKEN_URL = "https://secure.soundcloud.com/oauth/token"


def _build_response(status_code: int, payload: dict) -> httpx.Response:
    request = httpx.Request("POST", TOKEN_URL)
    return httpx.Response(status_code, request=request, json=payload)


class DummyClient:
    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = responses
        self.calls: list[dict[str, object]] = []

    async def post(self, url: str, data=None, headers=None):  # noqa: ANN001 - test stub
        self.calls.append({"url": url, "data": data, "headers": headers})
        index = len(self.calls) - 1
        if index >= len(self.responses):
            index = len(self.responses) - 1
        return self.responses[index]


def test_init_missing_credentials_raises() -> None:
    with pytest.raises(SoundCloudConfigurationError):
        SoundCloudTokenManager(
            client_id=None,
            client_secret=VALID_CLIENT_SECRET,
        )

    with pytest.raises(SoundCloudConfigurationError):
        SoundCloudTokenManager(
            client_id=VALID_CLIENT_ID,
            client_secret=None,
        )


@pytest.mark.asyncio
async def test_get_token_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    dummy_client = DummyClient([_build_response(200, {"access_token": "token-123", "expires_in": 3600})])

    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        yield dummy_client

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SoundCloudTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        oauth_url=TOKEN_URL,
    )

    token = await manager.get_token()
    token_again = await manager.get_token()

    assert token == "token-123"
    assert token_again == "token-123"
    assert len(dummy_client.calls) == 1


@pytest.mark.asyncio
async def test_get_token_concurrent_refresh_uses_single_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dummy_client = DummyClient([_build_response(200, {"access_token": "token-abc", "expires_in": 3600})])

    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        await asyncio.sleep(0.01)
        yield dummy_client

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SoundCloudTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        oauth_url=TOKEN_URL,
    )

    tokens = await asyncio.gather(*(manager.get_token() for _ in range(8)))
    assert tokens == ["token-abc"] * 8
    assert len(dummy_client.calls) == 1


@pytest.mark.asyncio
async def test_get_token_invalid_schema_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    dummy_client = DummyClient([_build_response(200, {"expires_in": 3600})])

    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        yield dummy_client

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SoundCloudTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        oauth_url=TOKEN_URL,
    )

    with pytest.raises(SoundCloudResponseError, match="schema invalid"):
        await manager.get_token()


@pytest.mark.asyncio
async def test_get_token_http_failure_raises_request_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dummy_client = DummyClient([_build_response(401, {"error": "invalid_client"})])

    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        yield dummy_client

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SoundCloudTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        oauth_url=TOKEN_URL,
    )

    with pytest.raises(SoundCloudRequestError, match="Failed to request SoundCloud token"):
        await manager.get_token()
