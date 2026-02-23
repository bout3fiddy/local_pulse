"""Utilities for time-based search intents (Today / Weekend).

These are intentionally language-agnostic: the client sends a structured intent
instead of relying on parsing keywords like "tonight" or "this weekend".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

TimeIntent = Literal["today", "weekend"]

# datetime.weekday(): Monday=0 .. Sunday=6
_WEEKDAY_FRIDAY = 4
_WEEKDAY_SATURDAY = 5


@dataclass(frozen=True)
class TimeWindow:
    start_utc: datetime
    end_utc: datetime


def _resolve_tz(timezone_name: str | None) -> ZoneInfo:
    if not timezone_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(timezone_name)
    except Exception:
        # Be resilient to clients sending invalid/unknown timezone IDs.
        return ZoneInfo("UTC")


def resolve_timezone_name(timezone_name: str | None) -> str:
    """Return a valid IANA timezone name, falling back to UTC."""
    return _resolve_tz(timezone_name).key


def _start_of_day(d: date, tz: ZoneInfo) -> datetime:
    # Use datetime.combine so DST transitions behave correctly for local midnights.
    return datetime.combine(d, time.min, tzinfo=tz)


def compute_time_window(
    intent: TimeIntent,
    *,
    timezone_name: str | None,
    now_utc: datetime | None = None,
) -> TimeWindow:
    """Compute a [start, end) UTC time window for a structured time intent."""
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    tz = _resolve_tz(timezone_name)
    now_local = now_utc.astimezone(tz)

    if intent == "today":
        start_local = _start_of_day(now_local.date(), tz)
        end_local = start_local + timedelta(days=1)
    elif intent == "weekend":
        # Define "weekend" as Saturday 00:00 through Monday 00:00 in the user's timezone.
        weekday = now_local.weekday()  # Monday=0 .. Sunday=6
        if weekday <= _WEEKDAY_FRIDAY:
            saturday = now_local.date() + timedelta(days=(_WEEKDAY_SATURDAY - weekday))
        elif weekday == _WEEKDAY_SATURDAY:
            saturday = now_local.date()
        else:
            # Sunday: use the current weekend (yesterday was Saturday).
            saturday = now_local.date() - timedelta(days=1)

        start_local = _start_of_day(saturday, tz)
        end_local = start_local + timedelta(days=2)
    else:  # pragma: no cover
        raise ValueError(f"Unsupported intent: {intent}")

    return TimeWindow(
        start_utc=start_local.astimezone(timezone.utc),
        end_utc=end_local.astimezone(timezone.utc),
    )


__all__ = ["TimeIntent", "TimeWindow", "compute_time_window", "resolve_timezone_name"]
