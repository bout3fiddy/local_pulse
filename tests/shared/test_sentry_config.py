"""Tests for shared Sentry initialization rules."""

from unittest.mock import patch

from apps.shared.sentry_config import init_sentry

TEST_DSN = "https://example@sentry.io/12345"
SERVICE_NAME = "frontend"


def test_init_sentry_skips_non_production_environments() -> None:
    """Sentry should stay disabled outside production even when DSN is present."""
    with (
        patch("apps.shared.sentry_config.get_environment", return_value="staging"),
        patch("apps.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=TEST_DSN)

    sentry_init.assert_not_called()


def test_init_sentry_initializes_for_production() -> None:
    """Sentry should initialize in production with normalized environment tag."""
    with (
        patch("apps.shared.sentry_config.get_environment", return_value=" Production "),
        patch("apps.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=TEST_DSN)

    sentry_init.assert_called_once()
    call_kwargs = sentry_init.call_args.kwargs
    assert call_kwargs["dsn"] == TEST_DSN
    assert call_kwargs["environment"] == "production"
    assert call_kwargs["server_name"] == SERVICE_NAME
