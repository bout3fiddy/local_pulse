"""Shared event-expiration helpers for SEO-facing routes and queries."""

from datetime import datetime, timedelta, timezone

EXPIRED_EVENT_GRACE_DAYS = 7


def _normalize_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def latest_event_occurrence(
    event_datetime: datetime | None,
    event_datetimes: list[datetime] | None,
) -> datetime | None:
    """Return the latest known event occurrence across primary and auxiliary dates."""
    candidates = [_normalize_datetime(event_datetime)]
    candidates.extend(_normalize_datetime(dt) for dt in (event_datetimes or []))
    resolved = [candidate for candidate in candidates if candidate is not None]
    if not resolved:
        return None
    return max(resolved)


def expiration_cutoff(*, now: datetime | None = None) -> datetime:
    reference = _normalize_datetime(now) or datetime.now(timezone.utc)
    return reference - timedelta(days=EXPIRED_EVENT_GRACE_DAYS)


def is_event_expired(
    event_datetime: datetime | None,
    event_datetimes: list[datetime] | None = None,
    *,
    now: datetime | None = None,
) -> bool:
    """Check whether the latest known event occurrence is outside the grace window."""
    latest_occurrence = latest_event_occurrence(event_datetime, event_datetimes)
    if latest_occurrence is None:
        return False
    return latest_occurrence < expiration_cutoff(now=now)
