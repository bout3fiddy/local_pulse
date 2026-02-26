"""
Tests for SpotifyTokenManager async token handling.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
import pytest

from local_pulse.pipeline.enrichment.extractors.spotify_errors import SpotifyConfigurationError, SpotifyRequestError
from local_pulse.pipeline.enrichment.extractors.spotify_token_manager import SpotifyConfig, SpotifyTokenManager
from local_pulse.shared.settings import settings

VALID_CLIENT_ID = "test_client_id_12345"
VALID_CLIENT_SECRET = "test_client_secret_67890"


def _build_response(status_code: int, payload: dict) -> httpx.Response:
    request = httpx.Request("POST", "https://accounts.spotify.com/api/token")
    return httpx.Response(status_code, request=request, json=payload)


class DummyClient:
    def __init__(self, response: httpx.Response) -> None:
        self.response = response
        self.calls: list[dict[str, object]] = []

    async def post(self, url: str, data=None, headers=None):  # noqa: ANN001 - test stub
        self.calls.append({"url": url, "data": data, "headers": headers})
        return self.response


@pytest.fixture
def mock_config() -> SpotifyConfig:
    return SpotifyConfig(spotify_timeout_seconds=10)


@pytest.fixture
def dummy_client() -> DummyClient:
    response = _build_response(200, {"access_token": "token-123", "expires_in": 3600})
    return DummyClient(response)


def test_init_missing_client_id_raises(
    mock_config: SpotifyConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "spotify_client_id", None)
    with pytest.raises(SpotifyConfigurationError, match="Spotify Client ID is required"):
        SpotifyTokenManager(client_id=None, client_secret=VALID_CLIENT_SECRET, config=mock_config)


def test_init_missing_client_secret_raises(
    mock_config: SpotifyConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "spotify_client_secret", None)
    with pytest.raises(SpotifyConfigurationError, match="Spotify Client Secret is required"):
        SpotifyTokenManager(client_id=VALID_CLIENT_ID, client_secret=None, config=mock_config)


@pytest.mark.asyncio
async def test_get_access_token_caches(monkeypatch: pytest.MonkeyPatch, dummy_client: DummyClient) -> None:
    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        yield dummy_client

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.spotify_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SpotifyTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        config=SpotifyConfig(spotify_timeout_seconds=10),
    )

    token = await manager.get_access_token()
    token_again = await manager.get_access_token()

    assert token == "token-123"
    assert token_again == "token-123"
    assert len(dummy_client.calls) == 1


@pytest.mark.asyncio
async def test_get_access_token_force_refresh(monkeypatch: pytest.MonkeyPatch, dummy_client: DummyClient) -> None:
    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        yield dummy_client

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.spotify_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SpotifyTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        config=SpotifyConfig(spotify_timeout_seconds=10),
    )

    await manager.get_access_token()
    await manager.get_access_token(force_refresh=True)

    assert len(dummy_client.calls) == 2


@pytest.mark.asyncio
async def test_get_access_token_invalid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    response = _build_response(200, {"expires_in": 3600})
    dummy = DummyClient(response)

    @asynccontextmanager
    async def fake_http_client(*, timeout=None):  # noqa: ANN001 - test stub
        yield dummy

    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.spotify_token_manager.async_http_client",
        fake_http_client,
    )

    manager = SpotifyTokenManager(
        client_id=VALID_CLIENT_ID,
        client_secret=VALID_CLIENT_SECRET,
        config=SpotifyConfig(spotify_timeout_seconds=10),
    )

    with pytest.raises(SpotifyRequestError, match="Spotify token response missing"):
        await manager.get_access_token()
