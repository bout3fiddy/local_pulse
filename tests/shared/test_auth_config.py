"""Tests for shared auth config payload helpers."""

from types import SimpleNamespace

from local_pulse.shared.auth_config import (
    AuthConfigValues,
    auth_config_values_from_settings,
    build_auth_config_payload,
)

WORKOS_CLIENT_ID = "client_test123"


def test_auth_config_values_from_settings_reads_workos_client_id() -> None:
    settings_obj = SimpleNamespace(
        workos_client_id=WORKOS_CLIENT_ID,
        workos_redirect_uri="https://app.example.com/callback",
    )

    values = auth_config_values_from_settings(settings_obj)  # type: ignore[arg-type]

    assert values == AuthConfigValues(
        workos_client_id=WORKOS_CLIENT_ID,
        redirect_uri="https://app.example.com/callback",
    )


def test_auth_config_values_from_settings_requires_redirect_uri_for_workos() -> None:
    settings_obj = SimpleNamespace(
        workos_client_id=WORKOS_CLIENT_ID,
        workos_redirect_uri=None,
        site_url="http://localhost:8000",
    )

    values = auth_config_values_from_settings(settings_obj)  # type: ignore[arg-type]

    assert values == AuthConfigValues(
        workos_client_id=WORKOS_CLIENT_ID,
        redirect_uri="http://localhost:8000/auth/callback",
    )


def test_build_auth_config_payload_without_bypass() -> None:
    values = AuthConfigValues(
        workos_client_id=WORKOS_CLIENT_ID,
        redirect_uri="https://app.example.com/callback",
    )

    payload = build_auth_config_payload(values=values, bypass_user=None, bypass_token=None)

    assert payload == {
        "provider": "workos",
        "workos_client_id": WORKOS_CLIENT_ID,
        "redirect_uri": "https://app.example.com/callback",
        "session_cookie_present": False,
    }


def test_build_auth_config_payload_with_bypass() -> None:
    values = AuthConfigValues(
        workos_client_id=WORKOS_CLIENT_ID,
        redirect_uri="https://app.example.com/callback",
    )

    payload = build_auth_config_payload(
        values=values,
        bypass_user={"id": "bypass-user", "email": "user@example.com"},
        bypass_token="local-token",
    )

    assert payload["auth_bypass"] is True
    assert payload["auth_bypass_user"] == {"id": "bypass-user", "email": "user@example.com"}
    assert payload["auth_bypass_token"] == "local-token"
