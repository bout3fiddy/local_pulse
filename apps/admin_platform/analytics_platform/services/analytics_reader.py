"""Protocol definition for analytics query services."""

from __future__ import annotations

import datetime as dt
from typing import Protocol


class AnalyticsReader(Protocol):
    async def fetch_daily_engagement(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict]: ...

    async def fetch_mau(self, start: dt.datetime, end: dt.datetime) -> int: ...

    async def fetch_wau_series(self, start_date: dt.date, end_date: dt.date) -> list[dict]: ...

    async def fetch_churn(
        self,
        prev_start: dt.datetime,
        prev_end: dt.datetime,
        curr_start: dt.datetime,
        curr_end: dt.datetime,
    ) -> int: ...

    async def fetch_funnel_search_view_like(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[str, int]: ...

    async def fetch_funnel_upload(self, start: dt.datetime, end: dt.datetime) -> dict[str, int]: ...

    async def fetch_top_queries(self, day: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_top_posters(self, week_start: dt.date, limit: int = 50) -> list[dict]: ...

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[dict]: ...
