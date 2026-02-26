"""Tests for shared auth config payload helpers."""

from __future__ import annotations

from types import SimpleNamespace

from local_pulse.shared.auth_config import (
    AuthConfigValues,
    auth_config_values_from_settings,
    build_auth_config_payload,
)

SUPABASE_URL = "https://supabase.local"
SUPABASE_BROWSER_URL = "https://supabase.browser.local"
SUPABASE_PUBLISHABLE_KEY = "anon-key"


def test_auth_config_values_from_settings_prefers_browser_url() -> None:
    settings_obj = SimpleNamespace(
        supabase_url=SUPABASE_URL,
        supabase_browser_url=SUPABASE_BROWSER_URL,
        supabase_publishable_key=SUPABASE_PUBLISHABLE_KEY,
    )

    values = auth_config_values_from_settings(settings_obj)  # type: ignore[arg-type]

    assert values == AuthConfigValues(
        supabase_url=SUPABASE_BROWSER_URL,
        supabase_anon_key=SUPABASE_PUBLISHABLE_KEY,
    )


def test_build_auth_config_payload_without_bypass() -> None:
    values = AuthConfigValues(supabase_url=SUPABASE_URL, supabase_anon_key=SUPABASE_PUBLISHABLE_KEY)

    payload = build_auth_config_payload(values=values, bypass_user=None, bypass_token=None)

    assert payload == {
        "provider": "supabase",
        "supabase_url": SUPABASE_URL,
        "supabase_anon_key": SUPABASE_PUBLISHABLE_KEY,
    }


def test_build_auth_config_payload_with_bypass() -> None:
    values = AuthConfigValues(supabase_url=SUPABASE_URL, supabase_anon_key=SUPABASE_PUBLISHABLE_KEY)

    payload = build_auth_config_payload(
        values=values,
        bypass_user={"id": "bypass-user", "email": "user@example.com"},
        bypass_token="local-token",
    )

    assert payload["auth_bypass"] is True
    assert payload["auth_bypass_user"] == {"id": "bypass-user", "email": "user@example.com"}
    assert payload["auth_bypass_token"] == "local-token"
