"""Protocol definition for analytics query services."""

from __future__ import annotations

import datetime as dt
from typing import Protocol


class AnalyticsReader(Protocol):
    async def fetch_daily_engagement(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_session_rollups(self, start_date: dt.date, end_date: dt.date) -> list[dict]: ...

    async def fetch_mau(self, start: dt.datetime, end: dt.datetime) -> int: ...

    async def fetch_wau_series(self, start_date: dt.date, end_date: dt.date) -> list[dict]: ...

    async def fetch_engagement_by_weekday(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[dict]: ...

    async def fetch_engagement_by_hour(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[dict]: ...

    async def fetch_churn(
        self,
        prev_start: dt.datetime,
        prev_end: dt.datetime,
        curr_start: dt.datetime,
        curr_end: dt.datetime,
    ) -> int: ...

    async def fetch_churn_breakdown(
        self, day: dt.date, window_days: int, limit: int = 25
    ) -> list[dict]: ...

    async def fetch_funnel_search_view_like(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[str, int]: ...

    async def fetch_funnel_upload(self, start: dt.datetime, end: dt.datetime) -> dict[str, int]: ...

    async def fetch_top_queries(self, day: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_top_posters(self, week_start: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_content_daily(self, day: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[dict]: ...

    async def fetch_search_quality_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_search_satisfaction_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_sentry_project_stats(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_sentry_top_issues(self, day: dt.date, limit: int = 20) -> list[dict]: ...

    async def fetch_costs_daily(self, start_date: dt.date, end_date: dt.date) -> list[dict]: ...

    async def fetch_costs_breakdown(self, day: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_costs_daily_by_vendor(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_openrouter_usage(self, day: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_openrouter_usage_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict]: ...

    async def fetch_openrouter_calls(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict]: ...

    async def fetch_gcp_costs_preview(
        self,
        day: dt.date | None,
        limit: int = 50,
        *,
        allow_fallback_day: bool = False,
    ) -> list[dict]: ...

    async def fetch_gcp_costs_preview_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict]: ...

    async def fetch_ga_acquisition_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_ga_acquisition_channels(self, day: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_ga_geo_device(self, day: dt.date, limit: int = 50) -> list[dict]: ...
