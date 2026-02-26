"""Summary aggregation service for admin analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
from collections.abc import Callable
from typing import Any

from local_pulse.admin_platform.analytics_platform.services.analytics_reader import (
    SummaryAnalyticsReader,
)
from local_pulse.admin_platform.analytics_platform.services.metrics_registry import (
    average_retention,
)
from local_pulse.admin_platform.analytics_platform.utils.dates import utc_now, week_start_utc
from local_pulse.admin_platform.models import AnalyticsSummaryResponse

SUMMARY_TOP_LIMIT = 10


class AnalyticsSummaryService:
    """Build summary response payloads from analytics reader primitives."""

    def __init__(
        self,
        analytics: SummaryAnalyticsReader,
        *,
        now_provider: Callable[[], dt.datetime] = utc_now,
    ) -> None:
        self._analytics = analytics
        self._now_provider = now_provider

    async def build_summary(self, days: int) -> AnalyticsSummaryResponse:
        end = self._now_provider()
        start = end - dt.timedelta(days=days)

        daily, wau_series, mau, churned, retention_rows = await asyncio.gather(
            self._analytics.fetch_daily_engagement(start.date(), end.date()),
            self._analytics.fetch_wau_series(start.date(), end.date()),
            self._analytics.fetch_mau(start, end),
            self._analytics.fetch_churn(
                prev_start=end - dt.timedelta(days=14),
                prev_end=end - dt.timedelta(days=7),
                curr_start=end - dt.timedelta(days=7),
                curr_end=end,
            ),
            self._analytics.fetch_retention(start, end),
        )
        top_queries, top_posters = await self._fetch_top_lists(end.date())

        return AnalyticsSummaryResponse(
            window_days=days,
            latest_day=daily[-1]["day"] if daily else None,
            dau=daily[-1]["active_users"] if daily else 0,
            wau=wau_series[-1]["wau"] if wau_series else 0,
            mau=mau,
            churned_users=churned,
            retention_d7=average_retention(retention_rows, "d7"),
            top_queries=top_queries,
            top_posters=top_posters,
        )

    async def _fetch_top_lists(
        self,
        latest_day: dt.date,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        top_day = latest_day - dt.timedelta(days=1)
        week_start = week_start_utc(top_day)
        top_queries, top_posters = await asyncio.gather(
            self._analytics.fetch_top_queries(top_day, limit=SUMMARY_TOP_LIMIT),
            self._analytics.fetch_top_posters(
                week_start,
                limit=SUMMARY_TOP_LIMIT,
            ),
        )
        return top_queries, top_posters
