"""Analytics query service facade (Supabase-first)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import asyncpg

from local_pulse.admin_platform.analytics_platform.services.analytics_query_domains import (
    ContentQueryDomain,
    CostQueryDomain,
    EngagementQueryDomain,
    Ga4QueryDomain,
    OpsQueryDomain,
)
from local_pulse.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from local_pulse.admin_platform.analytics_platform.services.query_executor import (
    QueryExecutor,
    row_to_dict,
)


class AnalyticsQueryService(AnalyticsReader):
    """Thin facade delegating analytics queries to domain-focused modules."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        executor = QueryExecutor(pool)
        self._engagement = EngagementQueryDomain(executor)
        self._content = ContentQueryDomain(executor)
        self._ops = OpsQueryDomain(executor)
        self._costs = CostQueryDomain(executor)
        self._ga4 = Ga4QueryDomain(executor)

    async def fetch_daily_engagement(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_daily_engagement(start_date, end_date)

    async def fetch_session_rollups(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_session_rollups(start_date, end_date)

    async def fetch_mau(self, start: dt.datetime, end: dt.datetime) -> int:
        return await self._engagement.fetch_mau(start, end)

    async def fetch_wau_series(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_wau_series(start_date, end_date)

    async def fetch_engagement_by_weekday(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_engagement_by_weekday(start, end)

    async def fetch_engagement_by_hour(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_engagement_by_hour(start, end)

    async def fetch_churn(
        self,
        prev_start: dt.datetime,
        prev_end: dt.datetime,
        curr_start: dt.datetime,
        curr_end: dt.datetime,
    ) -> int:
        return await self._engagement.fetch_churn(prev_start, prev_end, curr_start, curr_end)

    async def fetch_churn_breakdown(
        self, day: dt.date, window_days: int, limit: int = 25
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_churn_breakdown(day, window_days, limit)

    async def fetch_funnel_search_view_like(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[str, int]:
        return await self._engagement.fetch_funnel_search_view_like(start, end)

    async def fetch_funnel_upload(self, start: dt.datetime, end: dt.datetime) -> dict[str, int]:
        return await self._engagement.fetch_funnel_upload(start, end)

    async def fetch_top_queries(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        return await self._engagement.fetch_top_queries(day, limit)

    async def fetch_top_posters(self, week_start: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        return await self._content.fetch_top_posters(week_start, limit)

    async def fetch_content_daily(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        return await self._content.fetch_content_daily(day, limit)

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[dict[str, Any]]:
        return await self._engagement.fetch_retention(start, end)

    async def fetch_search_quality_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_search_quality_daily(start_date, end_date)

    async def fetch_search_satisfaction_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._engagement.fetch_search_satisfaction_daily(start_date, end_date)

    async def fetch_sentry_project_stats(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._ops.fetch_sentry_project_stats(start_date, end_date)

    async def fetch_sentry_top_issues(self, day: dt.date, limit: int = 20) -> list[dict[str, Any]]:
        return await self._ops.fetch_sentry_top_issues(day, limit)

    async def fetch_costs_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._costs.fetch_costs_daily(start_date, end_date)

    async def fetch_costs_breakdown(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        return await self._costs.fetch_costs_breakdown(day, limit)

    async def fetch_costs_daily_by_vendor(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._costs.fetch_costs_daily_by_vendor(start_date, end_date)

    async def fetch_openrouter_usage(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        return await self._costs.fetch_openrouter_usage(day, limit)

    async def fetch_openrouter_usage_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        return await self._costs.fetch_openrouter_usage_range(start_date, end_date, limit)

    async def fetch_openrouter_calls(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        return await self._costs.fetch_openrouter_calls(start_date, end_date, limit)

    async def fetch_gcp_costs_preview(
        self,
        day: dt.date | None,
        limit: int = 50,
        *,
        allow_fallback_day: bool = False,
    ) -> list[dict[str, Any]]:
        return await self._costs.fetch_gcp_costs_preview(
            day,
            limit,
            allow_fallback_day=allow_fallback_day,
        )

    async def fetch_gcp_costs_preview_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        return await self._costs.fetch_gcp_costs_preview_range(start_date, end_date, limit)

    async def fetch_ga_acquisition_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        return await self._ga4.fetch_ga_acquisition_daily(start_date, end_date)

    async def fetch_ga_acquisition_channels(
        self, day: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        return await self._ga4.fetch_ga_acquisition_channels(day, limit)

    async def fetch_ga_geo_device(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        return await self._ga4.fetch_ga_geo_device(day, limit)


def _row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    """Compatibility wrapper for existing tests/imports."""
    return row_to_dict(row)
