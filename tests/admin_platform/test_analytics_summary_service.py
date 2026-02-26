"""Tests for analytics summary aggregation service."""

from __future__ import annotations

import asyncio
import datetime as dt
from unittest.mock import AsyncMock

import pytest

from local_pulse.admin_platform.analytics_platform.services.summary_service import (
    SUMMARY_TOP_LIMIT,
    AnalyticsSummaryService,
)
from local_pulse.admin_platform.analytics_platform.utils.dates import week_start_utc


class StubSummaryAnalytics:
    def __init__(self) -> None:
        self.fetch_daily_engagement = AsyncMock()
        self.fetch_wau_series = AsyncMock()
        self.fetch_mau = AsyncMock()
        self.fetch_churn = AsyncMock()
        self.fetch_retention = AsyncMock()
        self.fetch_top_queries = AsyncMock()
        self.fetch_top_posters = AsyncMock()


@pytest.mark.asyncio
async def test_build_summary_aggregates_metrics_and_top_lists() -> None:
    now = dt.datetime(2026, 1, 18, 12, 0, tzinfo=dt.timezone.utc)
    analytics = StubSummaryAnalytics()
    analytics.fetch_daily_engagement.return_value = [
        {"day": "2026-01-17", "active_users": 11},
        {"day": "2026-01-18", "active_users": 12},
    ]
    analytics.fetch_wau_series.return_value = [{"wau": 44}]
    analytics.fetch_mau.return_value = 55
    analytics.fetch_churn.return_value = 6
    analytics.fetch_retention.return_value = [
        {"cohort_size": 10, "d7": 4},
        {"cohort_size": 20, "d7": 6},
    ]
    analytics.fetch_top_queries.return_value = [{"query": "ambient"}]
    analytics.fetch_top_posters.return_value = [{"poster_id": "poster-1"}]

    service = AnalyticsSummaryService(analytics, now_provider=lambda: now)
    response = await service.build_summary(days=30)

    assert response.latest_day == "2026-01-18"
    assert response.dau == 12
    assert response.wau == 44
    assert response.mau == 55
    assert response.churned_users == 6
    assert response.retention_d7 == pytest.approx(10 / 30)
    assert response.top_queries == [{"query": "ambient"}]
    assert response.top_posters == [{"poster_id": "poster-1"}]

    analytics.fetch_daily_engagement.assert_awaited_once_with(
        dt.date(2025, 12, 19),
        dt.date(2026, 1, 18),
    )
    analytics.fetch_top_queries.assert_awaited_once_with(
        dt.date(2026, 1, 17),
        limit=SUMMARY_TOP_LIMIT,
    )
    analytics.fetch_top_posters.assert_awaited_once_with(
        week_start_utc(dt.date(2026, 1, 17)),
        limit=SUMMARY_TOP_LIMIT,
    )


@pytest.mark.asyncio
async def test_build_summary_handles_empty_series() -> None:
    analytics = StubSummaryAnalytics()
    analytics.fetch_daily_engagement.return_value = []
    analytics.fetch_wau_series.return_value = []
    analytics.fetch_mau.return_value = 0
    analytics.fetch_churn.return_value = 0
    analytics.fetch_retention.return_value = []
    analytics.fetch_top_queries.return_value = []
    analytics.fetch_top_posters.return_value = []

    service = AnalyticsSummaryService(
        analytics,
        now_provider=lambda: dt.datetime(2026, 1, 18, 12, 0, tzinfo=dt.timezone.utc),
    )
    response = await service.build_summary(days=30)

    assert response.latest_day is None
    assert response.dau == 0
    assert response.wau == 0
    assert response.retention_d7 == 0.0


@pytest.mark.asyncio
async def test_fetch_top_lists_runs_queries_concurrently() -> None:
    analytics = StubSummaryAnalytics()
    queries_started = asyncio.Event()
    posters_started = asyncio.Event()

    async def fetch_top_queries(
        day: dt.date,
        *,
        limit: int,
    ) -> list[dict[str, str]]:
        assert day == dt.date(2026, 1, 17)
        assert limit == SUMMARY_TOP_LIMIT
        queries_started.set()
        await asyncio.wait_for(posters_started.wait(), timeout=0.2)
        return [{"query": "ambient"}]

    async def fetch_top_posters(
        week_start: dt.date,
        *,
        limit: int,
    ) -> list[dict[str, str]]:
        assert week_start == week_start_utc(dt.date(2026, 1, 17))
        assert limit == SUMMARY_TOP_LIMIT
        posters_started.set()
        await asyncio.wait_for(queries_started.wait(), timeout=0.2)
        return [{"poster_id": "poster-1"}]

    analytics.fetch_top_queries.side_effect = fetch_top_queries
    analytics.fetch_top_posters.side_effect = fetch_top_posters

    service = AnalyticsSummaryService(
        analytics,
        now_provider=lambda: dt.datetime(2026, 1, 18, 12, 0, tzinfo=dt.timezone.utc),
    )
    top_queries, top_posters = await service._fetch_top_lists(dt.date(2026, 1, 18))

    assert top_queries == [{"query": "ambient"}]
    assert top_posters == [{"poster_id": "poster-1"}]
    analytics.fetch_top_queries.assert_awaited_once()
    analytics.fetch_top_posters.assert_awaited_once()
