"""Rollup job orchestration for telemetry analytics."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from apps.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    TelemetryRollupRepository,
)
from apps.admin_platform.analytics_platform.utils.dates import week_start_utc
from apps.shared.settings import settings


@dataclass
class RollupResult:
    daily_rows: int
    top_queries_rows: int
    top_posters_rows: int
    session_rows: int
    user_day_rows: int
    churn_breakdown_rows: int
    search_quality_rows: int
    search_satisfaction_rows: int
    content_rows: int
    purged_rows: int
    rollup_purged_rows: int
    user_day_purged_rows: int


class TelemetryRollupService:
    """Runs daily rollups and purge operations."""

    def __init__(self, repository: TelemetryRollupRepository) -> None:
        self._repository = repository

    async def run_daily_rollups(
        self,
        *,
        days_back: int = 2,
        top_queries_limit: int = 500,
        top_posters_limit: int = 200,
    ) -> RollupResult:
        """Compute rollups for the last N days and purge old raw telemetry."""
        if days_back < 1:
            raise ValueError("days_back must be >= 1")

        utc_now = dt.datetime.now(dt.timezone.utc)
        start_date = (utc_now - dt.timedelta(days=days_back)).date()
        end_date = utc_now.date() + dt.timedelta(days=1)
        start = dt.datetime.combine(start_date, dt.time.min, tzinfo=dt.timezone.utc)
        end = dt.datetime.combine(end_date, dt.time.min, tzinfo=dt.timezone.utc)

        daily_rows = await self._repository.upsert_daily_rollups(start, end)
        session_rows = await self._repository.upsert_session_rollups(start, end)
        user_day_rows = await self._repository.upsert_user_day(start, end)
        search_quality_rows = await self._repository.upsert_search_quality(start, end)
        search_satisfaction_rows = await self._repository.upsert_search_satisfaction(start, end)
        content_rows = await self._repository.upsert_content_daily(start, end)

        top_queries_rows = 0
        churn_breakdown_rows = 0
        for offset in range(days_back):
            day = (utc_now - dt.timedelta(days=offset + 1)).date()
            top_queries_rows += await self._repository.refresh_top_queries(
                day, limit=top_queries_limit
            )
            churn_breakdown_rows += await self._repository.refresh_churn_breakdown(day, 7)
            churn_breakdown_rows += await self._repository.refresh_churn_breakdown(day, 14)

        week_start = week_start_utc((utc_now - dt.timedelta(days=1)).date())
        top_posters_rows = await self._repository.refresh_top_posters_weekly(
            week_start, limit=top_posters_limit
        )

        purge_before = utc_now - dt.timedelta(days=settings.analytics_raw_retention_days)
        purged_rows = await self._repository.purge_raw_telemetry(purge_before)

        rollup_before = (
            utc_now - dt.timedelta(days=settings.analytics_rollup_retention_days)
        ).date()
        rollup_purged_rows = 0
        rollup_purged_rows += await self._repository.purge_daily_rollups(rollup_before)
        rollup_purged_rows += await self._repository.purge_top_queries(rollup_before)
        rollup_purged_rows += await self._repository.purge_top_posters(rollup_before)
        rollup_purged_rows += await self._repository.purge_session_rollups(rollup_before)
        rollup_purged_rows += await self._repository.purge_churn_breakdown(rollup_before)
        rollup_purged_rows += await self._repository.purge_search_quality(rollup_before)
        rollup_purged_rows += await self._repository.purge_search_satisfaction(rollup_before)
        rollup_purged_rows += await self._repository.purge_content_daily(rollup_before)

        user_day_before = (
            utc_now - dt.timedelta(days=settings.analytics_user_day_retention_days)
        ).date()
        user_day_purged_rows = await self._repository.purge_user_day(user_day_before)

        return RollupResult(
            daily_rows=daily_rows,
            top_queries_rows=top_queries_rows,
            top_posters_rows=top_posters_rows,
            session_rows=session_rows,
            user_day_rows=user_day_rows,
            churn_breakdown_rows=churn_breakdown_rows,
            search_quality_rows=search_quality_rows,
            search_satisfaction_rows=search_satisfaction_rows,
            content_rows=content_rows,
            purged_rows=purged_rows,
            rollup_purged_rows=rollup_purged_rows,
            user_day_purged_rows=user_day_purged_rows,
        )
