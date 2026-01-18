"""Tests for analytics query service SQL composition."""

from __future__ import annotations

import datetime as dt
import pytest

from apps.admin_platform.analytics_platform.services.analytics_query_service import (
    AnalyticsQueryService,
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

    async def fetchrow(self, query: str, *args) -> dict[str, int]:
        self.query = query
        return {"searched": 0, "viewed": 0, "liked": 0}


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
