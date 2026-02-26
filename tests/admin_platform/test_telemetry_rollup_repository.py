"""Tests for telemetry rollup repository helpers."""

from __future__ import annotations

import datetime as dt

from local_pulse.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    _build_churn_breakdown_insert_params,
    _build_churn_window_bounds,
)
from local_pulse.admin_platform.analytics_platform.utils.telemetry import USER_ACTIVITY_EVENTS


def test_build_churn_window_bounds() -> None:
    day = dt.date(2026, 2, 24)

    window = _build_churn_window_bounds(day, 7)

    assert window.day == day
    assert window.window_days == 7
    assert window.start_prev == dt.datetime(2026, 2, 10, tzinfo=dt.timezone.utc)
    assert window.end_prev == dt.datetime(2026, 2, 17, tzinfo=dt.timezone.utc)
    assert window.start_curr == dt.datetime(2026, 2, 17, tzinfo=dt.timezone.utc)
    assert window.end_curr == dt.datetime(2026, 2, 24, tzinfo=dt.timezone.utc)


def test_build_churn_breakdown_insert_params() -> None:
    day = dt.date(2026, 2, 24)
    window = _build_churn_window_bounds(day, 14)

    params = _build_churn_breakdown_insert_params(window)

    assert params[0] == day
    assert params[1] == 14
    assert params[2] == dt.datetime(2026, 1, 27, tzinfo=dt.timezone.utc)
    assert params[3] == dt.datetime(2026, 2, 10, tzinfo=dt.timezone.utc)
    assert params[4] == dt.datetime(2026, 2, 10, tzinfo=dt.timezone.utc)
    assert params[5] == dt.datetime(2026, 2, 24, tzinfo=dt.timezone.utc)
    assert params[6] == list(USER_ACTIVITY_EVENTS)
