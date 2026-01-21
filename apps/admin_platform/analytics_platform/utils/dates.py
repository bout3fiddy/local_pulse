"""Date helpers for analytics."""

from __future__ import annotations

import datetime as dt


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def date_days_ago(days: int) -> dt.date:
    return (utc_now() - dt.timedelta(days=days)).date()


def week_start_utc(day: dt.date) -> dt.date:
    """Return Monday-start week in UTC for a given date."""
    weekday = day.weekday()  # Monday=0
    return day - dt.timedelta(days=weekday)
