"""Unit tests for consent route timing helpers."""

from __future__ import annotations

import os

import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from local_pulse.public_runtime.api import consent_routes


def test_consent_route_timing_logs_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    observed_calls: list[tuple[str, float]] = []

    monkeypatch.setattr(consent_routes, "start_timer", lambda: 12.5)
    monkeypatch.setattr(
        consent_routes,
        "log_timing_always",
        lambda *, logger, label, start: observed_calls.append((label, start)),
    )

    with consent_routes._consent_route_timing("api.consent.test"):
        pass

    assert observed_calls == [("api.consent.test", 12.5)]


def test_consent_route_timing_logs_on_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    observed_calls: list[tuple[str, float]] = []

    monkeypatch.setattr(consent_routes, "start_timer", lambda: 9.0)
    monkeypatch.setattr(
        consent_routes,
        "log_timing_always",
        lambda *, logger, label, start: observed_calls.append((label, start)),
    )

    with pytest.raises(RuntimeError, match="boom"):
        with consent_routes._consent_route_timing("api.consent.error"):
            raise RuntimeError("boom")

    assert observed_calls == [("api.consent.error", 9.0)]
