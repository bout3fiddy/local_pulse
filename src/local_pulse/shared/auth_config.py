"""Shared auth-config payload builders and settings adapters."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from local_pulse.shared.settings import Settings


@dataclass(frozen=True)
class AuthConfigValues:
    """Runtime auth-config values used by auth config routes."""

    provider: str
    provider_config: dict[str, Any]


def auth_config_values_from_settings(resolved: Settings) -> AuthConfigValues:
    """Build auth-config values from a shared Settings object."""
    provider_config: dict[str, Any] = {}
    if resolved.auth_provider == "hanko" and resolved.hanko_api_url:
        provider_config["api_url"] = resolved.hanko_api_url
    return AuthConfigValues(
        provider=resolved.auth_provider,
        provider_config=provider_config,
    )


def build_auth_config_payload(
    *,
    values: AuthConfigValues,
    bypass_user: Mapping[str, Any] | None,
    bypass_token: str | None,
) -> dict[str, Any]:
    """Build the auth-config response payload for runtime clients."""
    payload: dict[str, Any] = {
        "provider": values.provider,
        "provider_config": values.provider_config,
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
