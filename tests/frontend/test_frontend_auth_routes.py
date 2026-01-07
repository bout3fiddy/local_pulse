"""Tests for authentication configuration routes."""

from __future__ import annotations

import pytest

from apps.frontend.api.auth_routes import get_auth_config

SUPABASE_URL = "http://supabase.local"
SUPABASE_BROWSER_URL = "http://supabase.browser.local"
SUPABASE_PUBLISHABLE_KEY = "public-anon-key"


@pytest.mark.asyncio
async def test_get_auth_config_returns_supabase_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_BROWSER_URL", SUPABASE_BROWSER_URL)
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", SUPABASE_PUBLISHABLE_KEY)

    config = await get_auth_config()

    assert config == {
        "provider": "supabase",
        "supabase_url": SUPABASE_BROWSER_URL,
        "supabase_anon_key": SUPABASE_PUBLISHABLE_KEY,
    }
