"""Tests for shared Sentry initialization rules."""

from unittest.mock import patch

from local_pulse.shared.sentry_config import init_sentry

TEST_DSN = "https://example@sentry.io/12345"
SERVICE_NAME = "frontend"


def test_init_sentry_skips_non_production_environments() -> None:
    """Sentry should stay disabled outside production even when DSN is present."""
    with (
        patch("local_pulse.shared.sentry_config.get_environment", return_value="staging"),
        patch("local_pulse.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=TEST_DSN)

    sentry_init.assert_not_called()


def test_init_sentry_initializes_for_production() -> None:
    """Sentry should initialize in production with normalized environment tag."""
    with (
        patch("local_pulse.shared.sentry_config.get_environment", return_value=" Production "),
        patch("local_pulse.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=TEST_DSN)

    sentry_init.assert_called_once()
    call_kwargs = sentry_init.call_args.kwargs
    assert call_kwargs["dsn"] == TEST_DSN
    assert call_kwargs["environment"] == "production"
    assert call_kwargs["server_name"] == SERVICE_NAME


def test_init_sentry_strips_quoted_dsn_before_initializing() -> None:
    """Quoted DSNs from environment exports should not break startup."""
    with (
        patch("local_pulse.shared.sentry_config.get_environment", return_value="production"),
        patch("local_pulse.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=f'"{TEST_DSN}"')

    sentry_init.assert_called_once()
    assert sentry_init.call_args.kwargs["dsn"] == TEST_DSN


def test_init_sentry_registers_expected_transaction_filter() -> None:
    """Health transactions should be filtered out before send."""
    with (
        patch("local_pulse.shared.sentry_config.get_environment", return_value="production"),
        patch("local_pulse.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=TEST_DSN)

    before_send_transaction = sentry_init.call_args.kwargs["before_send_transaction"]
    assert before_send_transaction({"transaction": "/health"}, {}) is None

    other_event = {"transaction": "/api/v1/upload"}
    assert before_send_transaction(other_event, {}) == other_event


def test_init_sentry_registers_expected_event_filters() -> None:
    """Expected Spotify recommendation 404 events should be suppressed."""
    with (
        patch("local_pulse.shared.sentry_config.get_environment", return_value="production"),
        patch("local_pulse.shared.sentry_config.sentry_sdk.init") as sentry_init,
    ):
        init_sentry(service_name=SERVICE_NAME, dsn=TEST_DSN)

    before_send = sentry_init.call_args.kwargs["before_send"]
    spotify_404_event = {
        "logger": "spotipy.client",
        "message": "spotipy client returned 404 for /v1/recommendations",
        "tags": {},
    }
    assert before_send(spotify_404_event, {}) is None

    tagged_event = {
        "logger": "app.worker",
        "message": "non-spotify event",
        "tags": {"spotify_404_expected": "true"},
    }
    assert before_send(tagged_event, {}) is None

    keep_event = {
        "logger": "app.worker",
        "message": "unhandled error",
        "tags": {},
    }
    assert before_send(keep_event, {}) == keep_event
