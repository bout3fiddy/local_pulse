"""Protocol definitions for admin analytics query readers."""

from __future__ import annotations

import datetime as dt
from typing import Any, Protocol

AnalyticsRow = dict[str, Any]


class EngagementAnalyticsReader(Protocol):
    async def fetch_daily_engagement(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_session_rollups(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_mau(self, start: dt.datetime, end: dt.datetime) -> int: ...

    async def fetch_wau_series(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_engagement_by_weekday(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[AnalyticsRow]: ...

    async def fetch_engagement_by_hour(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[AnalyticsRow]: ...

    async def fetch_churn(
        self,
        prev_start: dt.datetime,
        prev_end: dt.datetime,
        curr_start: dt.datetime,
        curr_end: dt.datetime,
    ) -> int: ...

    async def fetch_churn_breakdown(
        self, day: dt.date, window_days: int, limit: int = 25
    ) -> list[AnalyticsRow]: ...

    async def fetch_funnel_search_view_like(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[str, int]: ...

    async def fetch_funnel_upload(self, start: dt.datetime, end: dt.datetime) -> dict[str, int]: ...

    async def fetch_top_queries(self, day: dt.date, limit: int = 50) -> list[AnalyticsRow]: ...

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[AnalyticsRow]: ...

    async def fetch_search_quality_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_search_satisfaction_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...


class ContentAnalyticsReader(Protocol):
    async def fetch_top_posters(
        self, week_start: dt.date, limit: int = 50
    ) -> list[AnalyticsRow]: ...

    async def fetch_content_daily(self, day: dt.date, limit: int = 50) -> list[AnalyticsRow]: ...


class ReliabilityAnalyticsReader(Protocol):
    async def fetch_sentry_project_stats(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_sentry_top_issues(
        self, day: dt.date, limit: int = 20
    ) -> list[AnalyticsRow]: ...


class CostAnalyticsReader(Protocol):
    async def fetch_costs_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_costs_breakdown(self, day: dt.date, limit: int = 50) -> list[AnalyticsRow]: ...

    async def fetch_costs_daily_by_vendor(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_openrouter_usage(self, day: dt.date, limit: int = 50) -> list[AnalyticsRow]: ...

    async def fetch_openrouter_usage_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[AnalyticsRow]: ...

    async def fetch_openrouter_calls(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[AnalyticsRow]: ...

    async def fetch_gcp_costs_preview(
        self,
        day: dt.date | None,
        limit: int = 50,
        *,
        allow_fallback_day: bool = False,
    ) -> list[AnalyticsRow]: ...

    async def fetch_gcp_costs_preview_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[AnalyticsRow]: ...


class AcquisitionAnalyticsReader(Protocol):
    async def fetch_ga_acquisition_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[AnalyticsRow]: ...

    async def fetch_ga_acquisition_channels(
        self, day: dt.date, limit: int = 50
    ) -> list[AnalyticsRow]: ...

    async def fetch_ga_geo_device(self, day: dt.date, limit: int = 50) -> list[AnalyticsRow]: ...


class SummaryAnalyticsReader(EngagementAnalyticsReader, ContentAnalyticsReader, Protocol):
    """Subset required by summary aggregation workflow."""


class AnalyticsReader(
    EngagementAnalyticsReader,
    ContentAnalyticsReader,
    ReliabilityAnalyticsReader,
    CostAnalyticsReader,
    AcquisitionAnalyticsReader,
    Protocol,
):
    """Full analytics read surface used across admin metrics APIs."""
