"""Tests for analytics query service SQL composition."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from uuid import uuid4
import pytest

from local_pulse.admin_platform.analytics_platform.services.analytics_query_service import (
    AnalyticsQueryService,
    _row_to_dict,
)


class _AsyncContext:
    def __init__(self, conn) -> None:
        self._conn = conn

    async def __aenter__(self):
        return self._conn

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class _CaptureConn:
    def __init__(self) -> None:
        self.query: str | None = None
        self.args: tuple[object, ...] = ()

    async def fetchrow(self, query: str, *args) -> dict[str, int]:
        self.query = query
        self.args = args
        return {"searched": 0, "viewed": 0, "liked": 0}

    async def fetch(self, query: str, *args) -> list[dict[str, int]]:
        self.query = query
        self.args = args
        return []


class _CapturePool:
    def __init__(self, conn: _CaptureConn) -> None:
        self._conn = conn

    def acquire(self) -> _AsyncContext:
        return _AsyncContext(self._conn)


@pytest.mark.asyncio
async def test_funnel_like_requires_view_and_search() -> None:
    conn = _CaptureConn()
    service = AnalyticsQueryService(_CapturePool(conn))

    await service.fetch_funnel_search_view_like(
        dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
        dt.datetime(2026, 1, 2, tzinfo=dt.timezone.utc),
    )

    assert conn.query is not None
    assert "AS liked" in conn.query
    liked_index = conn.query.index("AS liked")
    filter_index = conn.query.rfind("COUNT(*) FILTER", 0, liked_index)
    assert filter_index != -1
    liked_clause = conn.query[filter_index:liked_index]
    assert "t_view >= t_search" in liked_clause
    assert "t_like >= t_view" in liked_clause


@pytest.mark.asyncio
async def test_retention_activity_window_extends_past_end() -> None:
    conn = _CaptureConn()
    service = AnalyticsQueryService(_CapturePool(conn))

    start = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 1, 31, tzinfo=dt.timezone.utc)

    await service.fetch_retention(start, end)

    assert conn.query is not None
    normalized = " ".join(conn.query.split())
    assert "first_seen_day >= $1 AND first_seen_day < $2" in normalized
    assert "day >= $1 AND day < $3" in normalized
    assert conn.args == (start.date(), end.date(), end.date() + dt.timedelta(days=30))


def test_row_to_dict_coerces_uuid_and_decimal() -> None:
    now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    call_id = uuid4()
    row = {
        "created_at": now,
        "poster_id": call_id,
        "cost_usd": Decimal("12.34"),
        "metadata": '{"status": "ok"}',
    }

    result = _row_to_dict(row)

    assert result["created_at"] == now.isoformat()
    assert result["poster_id"] == str(call_id)
    assert result["cost_usd"] == 12.34
    assert result["metadata"] == {"status": "ok"}
