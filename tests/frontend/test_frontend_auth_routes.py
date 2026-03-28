"""Tests for authentication configuration routes."""

import os
from unittest.mock import patch

import pytest

from local_pulse.public_runtime.api import auth_routes
from local_pulse.shared.auth_config import AuthConfigValues

HANKO_API_URL = "https://test-uuid.hanko.io"


@pytest.mark.asyncio
async def test_get_auth_config_returns_provider_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            provider="hanko",
            provider_config={"api_url": HANKO_API_URL},
        ),
    )
    monkeypatch.setattr(auth_routes, "get_auth_bypass_user", lambda: None)

    config = await auth_routes.get_auth_config()

    assert config == {
        "provider": "hanko",
        "provider_config": {"api_url": HANKO_API_URL},
    }


@pytest.mark.asyncio
async def test_get_auth_config_includes_bypass_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            provider="hanko",
            provider_config={"api_url": HANKO_API_URL},
        ),
    )
    monkeypatch.setattr(
        auth_routes,
        "get_auth_bypass_user",
        lambda: {"id": "local-user", "email": "user@example.com"},
    )
    monkeypatch.setattr(auth_routes.settings, "auth_bypass_token", "bypass-token")

    config = await auth_routes.get_auth_config()

    assert config["auth_bypass"] is True
    assert config["auth_bypass_user"] == {"id": "local-user", "email": "user@example.com"}
    assert config["auth_bypass_token"] == "bypass-token"


@pytest.mark.asyncio
async def test_get_auth_config_normalizes_quoted_hanko_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_routes, "get_auth_bypass_user", lambda: None)

    with patch.dict(
        os.environ,
        {
            "AUTH_PROVIDER": "hanko",
            "HANKO_API_URL": f'"{HANKO_API_URL}"',
        },
        clear=True,
    ):
        config = await auth_routes.get_auth_config()

    assert config["provider"] == "hanko"
    assert config["provider_config"]["api_url"] == HANKO_API_URL
