"""Tests for authentication configuration routes."""

from __future__ import annotations

import pytest

from local_pulse.public_runtime.api import auth_routes
from local_pulse.shared.auth_config import AuthConfigValues

SUPABASE_URL = "http://supabase.local"
SUPABASE_BROWSER_URL = "http://supabase.browser.local"
SUPABASE_PUBLISHABLE_KEY = "public-anon-key"


@pytest.mark.asyncio
async def test_get_auth_config_returns_supabase_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            supabase_url=SUPABASE_BROWSER_URL,
            supabase_anon_key=SUPABASE_PUBLISHABLE_KEY,
        ),
    )
    monkeypatch.setattr(auth_routes, "get_auth_bypass_user", lambda: None)

    config = await auth_routes.get_auth_config()

    assert config == {
        "provider": "supabase",
        "supabase_url": SUPABASE_BROWSER_URL,
        "supabase_anon_key": SUPABASE_PUBLISHABLE_KEY,
    }


@pytest.mark.asyncio
async def test_get_auth_config_includes_bypass_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            supabase_url=SUPABASE_URL,
            supabase_anon_key=SUPABASE_PUBLISHABLE_KEY,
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
