"""Shared auth-config payload builders and settings adapters."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from local_pulse.shared.settings import Settings

WORKOS_PROVIDER = "workos"


@dataclass(frozen=True)
class AuthConfigValues:
    """Runtime auth-config values used by auth config routes."""

    workos_client_id: str | None


def auth_config_values_from_settings(resolved: Settings) -> AuthConfigValues:
    """Build auth-config values from a shared Settings object."""
    return AuthConfigValues(
        workos_client_id=resolved.workos_client_id,
    )


def build_auth_config_payload(
    *,
    values: AuthConfigValues,
    bypass_user: Mapping[str, Any] | None,
    bypass_token: str | None,
    provider: str = WORKOS_PROVIDER,
) -> dict[str, Any]:
    """Build the auth-config response payload for runtime clients."""
    payload: dict[str, Any] = {
        "provider": provider,
        "workos_client_id": values.workos_client_id,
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
