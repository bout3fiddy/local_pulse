"""Shared auth-config payload builders and settings adapters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from local_pulse.shared.settings import Settings

SUPABASE_PROVIDER = "supabase"


@dataclass(frozen=True)
class AuthConfigValues:
    """Runtime auth-config values used by auth config routes."""

    supabase_url: str | None
    supabase_anon_key: str | None


def auth_config_values_from_settings(resolved: Settings) -> AuthConfigValues:
    """Build auth-config values from a shared Settings object."""
    return AuthConfigValues(
        supabase_url=resolved.supabase_browser_url or resolved.supabase_url,
        supabase_anon_key=resolved.supabase_publishable_key,
    )


def build_auth_config_payload(
    *,
    values: AuthConfigValues,
    bypass_user: Mapping[str, Any] | None,
    bypass_token: str | None,
    provider: str = SUPABASE_PROVIDER,
) -> dict[str, Any]:
    """Build the auth-config response payload for runtime clients."""
    payload: dict[str, Any] = {
        "provider": provider,
        "supabase_url": values.supabase_url,
        "supabase_anon_key": values.supabase_anon_key,
    }
    if not bypass_user:
        return payload

    payload["auth_bypass"] = True
    payload["auth_bypass_user"] = {
        "id": str(bypass_user.get("id") or ""),
        "email": str(bypass_user.get("email") or ""),
    }
    payload["auth_bypass_token"] = bypass_token
    return payload
