"""Tests for authentication configuration routes."""


import os
from unittest.mock import patch

import pytest
from fastapi import Request

from local_pulse.public_runtime.api import auth_routes
from local_pulse.shared.auth_config import AuthConfigValues

WORKOS_CLIENT_ID = "client_test123"


def _request_with_cookie(cookie: str | None = None) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if cookie is not None:
        headers.append((b"cookie", cookie.encode("utf-8")))
    return Request({"type": "http", "headers": headers})


@pytest.mark.asyncio
async def test_get_auth_config_returns_workos_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            workos_client_id=WORKOS_CLIENT_ID,
            redirect_uri="https://app.example.com/callback",
        ),
    )
    monkeypatch.setattr(auth_routes, "get_auth_bypass_user", lambda: None)

    config = await auth_routes.get_auth_config(_request_with_cookie())

    assert config == {
        "provider": "workos",
        "workos_client_id": WORKOS_CLIENT_ID,
        "redirect_uri": "https://app.example.com/callback",
        "session_cookie_present": False,
    }


@pytest.mark.asyncio
async def test_get_auth_config_includes_bypass_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            workos_client_id=WORKOS_CLIENT_ID,
            redirect_uri="https://app.example.com/callback",
        ),
    )
    monkeypatch.setattr(
        auth_routes,
        "get_auth_bypass_user",
        lambda: {"id": "local-user", "email": "user@example.com"},
    )
    monkeypatch.setattr(auth_routes.settings, "auth_bypass_token", "bypass-token")

    config = await auth_routes.get_auth_config(_request_with_cookie("wos-session=test"))

    assert config["auth_bypass"] is True
    assert config["auth_bypass_user"] == {"id": "local-user", "email": "user@example.com"}
    assert config["auth_bypass_token"] == "bypass-token"
    assert config["session_cookie_present"] is True


@pytest.mark.asyncio
async def test_get_auth_config_normalizes_quoted_workos_environment_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_routes, "get_auth_bypass_user", lambda: None)

    with patch.dict(
        os.environ,
        {
            "WORKOS_CLIENT_ID": '"client_test123"',
            "WORKOS_REDIRECT_URI": '"https://app.example.com/callback"',
        },
        clear=True,
    ):
        config = await auth_routes.get_auth_config(_request_with_cookie())

    assert config == {
        "provider": "workos",
        "workos_client_id": WORKOS_CLIENT_ID,
        "redirect_uri": "https://app.example.com/callback",
        "session_cookie_present": False,
    }
