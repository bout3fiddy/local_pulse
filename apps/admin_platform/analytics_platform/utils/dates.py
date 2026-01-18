"""Date helpers for analytics."""

from __future__ import annotations

import datetime as dt


def week_start_utc(day: dt.date) -> dt.date:
    """Return Monday-start week in UTC for a given date."""
    weekday = day.weekday()  # Monday=0
    return day - dt.timedelta(days=weekday)
