"""Tests for shared auth config payload helpers."""

from types import SimpleNamespace

from local_pulse.shared.auth_config import (
    AuthConfigValues,
    auth_config_values_from_settings,
    build_auth_config_payload,
)

HANKO_API_URL = "https://test-uuid.hanko.io"


def test_auth_config_values_from_settings_reads_hanko_url() -> None:
    settings_obj = SimpleNamespace(
        auth_provider="hanko",
        hanko_api_url=HANKO_API_URL,
    )

    values = auth_config_values_from_settings(settings_obj)  # type: ignore[arg-type]

    assert values == AuthConfigValues(
        provider="hanko",
        provider_config={"api_url": HANKO_API_URL},
    )


def test_auth_config_values_from_settings_empty_when_no_url() -> None:
    settings_obj = SimpleNamespace(
        auth_provider="hanko",
        hanko_api_url=None,
    )

    values = auth_config_values_from_settings(settings_obj)  # type: ignore[arg-type]

    assert values == AuthConfigValues(
        provider="hanko",
        provider_config={},
    )


def test_build_auth_config_payload_without_bypass() -> None:
    values = AuthConfigValues(
        provider="hanko",
        provider_config={"api_url": HANKO_API_URL},
    )

    payload = build_auth_config_payload(values=values, bypass_user=None, bypass_token=None)

    assert payload == {
        "provider": "hanko",
        "provider_config": {"api_url": HANKO_API_URL},
    }


def test_build_auth_config_payload_with_bypass() -> None:
    values = AuthConfigValues(
        provider="hanko",
        provider_config={"api_url": HANKO_API_URL},
    )

    payload = build_auth_config_payload(
        values=values,
        bypass_user={"id": "bypass-user", "email": "user@example.com"},
        bypass_token="local-token",
    )

    assert payload["auth_bypass"] is True
    assert payload["auth_bypass_user"] == {"id": "bypass-user", "email": "user@example.com"}
    assert payload["auth_bypass_token"] == "local-token"
