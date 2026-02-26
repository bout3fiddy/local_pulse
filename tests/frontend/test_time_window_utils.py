"""Tests for public runtime time-window utilities."""

from datetime import datetime, timezone

import pytest

from local_pulse.public_runtime.utils.time_window import compute_time_window, resolve_timezone_name


def test_resolve_timezone_name_defaults_to_utc() -> None:
    assert resolve_timezone_name(None) == "UTC"
    assert resolve_timezone_name("") == "UTC"


def test_resolve_timezone_name_raises_for_invalid_value() -> None:
    with pytest.raises(ValueError, match="Invalid timezone"):
        resolve_timezone_name("Mars/Phobos")


def test_compute_time_window_today_handles_naive_now_utc() -> None:
    window = compute_time_window(
        "today",
        timezone_name="UTC",
        now_utc=datetime(2026, 2, 26, 13, 45, 0),
    )

    assert window.start_utc == datetime(2026, 2, 26, 0, 0, tzinfo=timezone.utc)
    assert window.end_utc == datetime(2026, 2, 27, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("now_utc", "expected_start"),
    [
        (datetime(2026, 2, 27, 12, 0, tzinfo=timezone.utc), datetime(2026, 2, 28, 0, 0)),  # Friday
        (datetime(2026, 2, 28, 5, 0, tzinfo=timezone.utc), datetime(2026, 2, 28, 0, 0)),  # Saturday
        (datetime(2026, 3, 1, 20, 0, tzinfo=timezone.utc), datetime(2026, 2, 28, 0, 0)),  # Sunday
    ],
)
def test_compute_time_window_weekend_bounds_in_utc(
    now_utc: datetime,
    expected_start: datetime,
) -> None:
    window = compute_time_window("weekend", timezone_name="UTC", now_utc=now_utc)

    assert window.start_utc == expected_start.replace(tzinfo=timezone.utc)
    assert window.end_utc == datetime(2026, 3, 2, 0, 0, tzinfo=timezone.utc)
