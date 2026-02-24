"""Rollup job orchestration for telemetry analytics."""

from __future__ import annotations

import datetime as dt
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from apps.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    TelemetryRollupRepository,
)
from apps.admin_platform.analytics_platform.utils.dates import week_start_utc
from apps.shared.settings import settings

RetentionCutoff = dt.datetime | dt.date
RetentionPolicyResolver = Callable[[dt.datetime], RetentionCutoff]

WINDOW_ROLLUP_OPERATION_MATRIX: tuple[tuple[str, str], ...] = (
    ("daily_rows", "upsert_daily_rollups"),
    ("session_rows", "upsert_session_rollups"),
    ("user_day_rows", "upsert_user_day"),
    ("search_quality_rows", "upsert_search_quality"),
    ("search_satisfaction_rows", "upsert_search_satisfaction"),
    ("content_rows", "upsert_content_daily"),
)

CHURN_WINDOW_DAYS: tuple[int, ...] = (7, 14)
ROLLUP_PURGE_OPERATION_MATRIX: tuple[str, ...] = (
    "purge_daily_rollups",
    "purge_top_queries",
    "purge_top_posters",
    "purge_session_rollups",
    "purge_churn_breakdown",
    "purge_search_quality",
    "purge_search_satisfaction",
    "purge_content_daily",
)


def _raw_retention_cutoff(utc_now: dt.datetime) -> dt.datetime:
    return utc_now - dt.timedelta(days=settings.analytics_raw_retention_days)


def _rollup_retention_cutoff(utc_now: dt.datetime) -> dt.date:
    return (utc_now - dt.timedelta(days=settings.analytics_rollup_retention_days)).date()


def _user_day_retention_cutoff(utc_now: dt.datetime) -> dt.date:
    return (utc_now - dt.timedelta(days=settings.analytics_user_day_retention_days)).date()


RETENTION_POLICY_REGISTRY: dict[str, RetentionPolicyResolver] = {
    "raw": _raw_retention_cutoff,
    "rollup": _rollup_retention_cutoff,
    "user_day": _user_day_retention_cutoff,
}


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

    @staticmethod
    def _resolve_retention_cutoff(policy_key: str, utc_now: dt.datetime) -> RetentionCutoff:
        return RETENTION_POLICY_REGISTRY[policy_key](utc_now)

    @staticmethod
    async def _accumulate(awaitables: list[Awaitable[int]]) -> int:
        total_rows = 0
        for awaitable in awaitables:
            total_rows += await awaitable
        return total_rows

    async def _run_window_rollups(
        self,
        *,
        start: dt.datetime,
        end: dt.datetime,
    ) -> dict[str, int]:
        results: dict[str, int] = {}
        for field_name, operation_name in WINDOW_ROLLUP_OPERATION_MATRIX:
            operation = getattr(self._repository, operation_name)
            results[field_name] = await operation(start, end)
        return results

    async def _run_day_rollups(
        self,
        *,
        utc_now: dt.datetime,
        days_back: int,
        top_queries_limit: int,
    ) -> tuple[int, int]:
        top_queries_rows = 0
        churn_breakdown_rows = 0
        for offset in range(days_back):
            day = (utc_now - dt.timedelta(days=offset + 1)).date()
            top_queries_rows += await self._repository.refresh_top_queries(
                day,
                limit=top_queries_limit,
            )
            for window_days in CHURN_WINDOW_DAYS:
                churn_breakdown_rows += await self._repository.refresh_churn_breakdown(
                    day, window_days
                )
        return top_queries_rows, churn_breakdown_rows

    async def _purge_rollup_history(self, rollup_before: dt.date) -> int:
        return await self._accumulate(
            [
                getattr(self._repository, operation_name)(rollup_before)
                for operation_name in ROLLUP_PURGE_OPERATION_MATRIX
            ]
        )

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

        window_rollups = await self._run_window_rollups(start=start, end=end)
        top_queries_rows, churn_breakdown_rows = await self._run_day_rollups(
            utc_now=utc_now,
            days_back=days_back,
            top_queries_limit=top_queries_limit,
        )

        week_start = week_start_utc((utc_now - dt.timedelta(days=1)).date())
        top_posters_rows = await self._repository.refresh_top_posters_weekly(
            week_start, limit=top_posters_limit
        )

        purge_before = self._resolve_retention_cutoff("raw", utc_now)
        purged_rows = await self._repository.purge_raw_telemetry(purge_before)

        rollup_before = self._resolve_retention_cutoff("rollup", utc_now)
        rollup_purged_rows = await self._purge_rollup_history(rollup_before)

        user_day_before = self._resolve_retention_cutoff("user_day", utc_now)
        user_day_purged_rows = await self._repository.purge_user_day(user_day_before)

        return RollupResult(
            daily_rows=window_rollups["daily_rows"],
            top_queries_rows=top_queries_rows,
            top_posters_rows=top_posters_rows,
            session_rows=window_rollups["session_rows"],
            user_day_rows=window_rollups["user_day_rows"],
            churn_breakdown_rows=churn_breakdown_rows,
            search_quality_rows=window_rollups["search_quality_rows"],
            search_satisfaction_rows=window_rollups["search_satisfaction_rows"],
            content_rows=window_rollups["content_rows"],
            purged_rows=purged_rows,
            rollup_purged_rows=rollup_purged_rows,
            user_day_purged_rows=user_day_purged_rows,
        )
