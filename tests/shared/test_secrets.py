"""Tests for shared secret normalization and lookup rules."""

from local_pulse.shared.secrets import get_secret


def test_get_secret_strips_wrapping_quotes(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", ' "quoted-secret" ')

    assert get_secret("OPENROUTER_API_KEY") == "quoted-secret"


def test_get_secret_treats_quoted_empty_values_as_missing(monkeypatch) -> None:
    monkeypatch.setenv("SENTRY_DSN", '""')

    assert get_secret("SENTRY_DSN") is None
