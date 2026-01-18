"""Metrics registry for admin analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from apps.admin_platform.analytics_platform.utils.dates import week_start_utc
from apps.shared.settings import settings

DASHBOARD_MIN_DAYS = settings.analytics_dashboard_min_days
DASHBOARD_MAX_DAYS = min(
    settings.analytics_dashboard_max_days, settings.analytics_raw_retention_days
)
CHURN_MAX_DAYS = min(
    settings.analytics_churn_window_max_days,
    max(3, settings.analytics_raw_retention_days // 2),
)


class DaysParams(BaseModel):
    days: int = Field(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS)


class ChurnParams(BaseModel):
    window_days: int = Field(7, ge=3, le=CHURN_MAX_DAYS)


class ChurnBreakdownParams(BaseModel):
    window_days: int = Field(7, ge=3, le=CHURN_MAX_DAYS)
    day: dt.date | None = None
    limit: int = Field(25, ge=1, le=200)


class ContentParams(BaseModel):
    day: dt.date | None = None
    limit: int = Field(50, ge=1, le=200)


class MetricNotFoundError(KeyError):
    """Raised when a metric id is not registered."""


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    description: str
    params_model: type[BaseModel]
    handler: Callable[[AnalyticsReader, BaseModel], Awaitable[Any]]


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _date_days_ago(days: int) -> dt.date:
    return (_utc_now() - dt.timedelta(days=days)).date()


def _average_retention(cohorts: list[dict], key: str) -> float:
    total_size = 0
    total_retained = 0
    for cohort in cohorts:
        size = int(cohort.get("cohort_size") or 0)
        retained = int(cohort.get(key) or 0)
        total_size += size
        total_retained += retained
    if total_size == 0:
        return 0.0
    return total_retained / total_size


async def _metric_overview(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    end = _utc_now()
    start = end - dt.timedelta(days=params.days)

    dau_series, mau, churn, retention_rows = await asyncio.gather(
        analytics.fetch_daily_engagement(start.date(), end.date()),
        analytics.fetch_mau(start, end),
        analytics.fetch_churn(
            prev_start=end - dt.timedelta(days=14),
            prev_end=end - dt.timedelta(days=7),
            curr_start=end - dt.timedelta(days=7),
            curr_end=end,
        ),
        analytics.fetch_retention(start, end),
    )
    retention_d7 = _average_retention(retention_rows, "d7")

    return {
        "mau": mau,
        "churned_users": churn,
        "retention_d7": retention_d7,
        "dau_series": dau_series,
    }


async def _metric_engagement(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    end = _utc_now().date()
    start = end - dt.timedelta(days=params.days)
    series, wau_series, session_series = await asyncio.gather(
        analytics.fetch_daily_engagement(start, end),
        analytics.fetch_wau_series(start, end),
        analytics.fetch_session_rollups(start, end),
    )
    mau = await analytics.fetch_mau(
        dt.datetime.combine(start, dt.time.min, tzinfo=dt.timezone.utc),
        dt.datetime.combine(end, dt.time.min, tzinfo=dt.timezone.utc),
    )
    return {
        "series": series,
        "wau_series": wau_series,
        "mau": mau,
        "session_series": session_series,
    }


async def _metric_search_quality(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    end = _utc_now().date()
    start = end - dt.timedelta(days=params.days)
    quality_daily, satisfaction_daily = await asyncio.gather(
        analytics.fetch_search_quality_daily(start, end),
        analytics.fetch_search_satisfaction_daily(start, end),
    )
    top_day = _date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=50)
    return {
        "quality_daily": quality_daily,
        "satisfaction_daily": satisfaction_daily,
        "top_queries": top_queries,
    }


async def _metric_content(analytics: AnalyticsReader, params: ContentParams) -> dict[str, Any]:
    target_day = params.day or _date_days_ago(1)
    daily = await analytics.fetch_content_daily(target_day, limit=params.limit)
    week_start = week_start_utc(target_day)
    top_posters = await analytics.fetch_top_posters(week_start, limit=params.limit)
    return {
        "day": target_day.isoformat(),
        "daily": daily,
        "top_posters": top_posters,
    }


async def _metric_retention(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    end = _utc_now()
    start = end - dt.timedelta(days=params.days)
    cohorts = await analytics.fetch_retention(start, end)
    return {"cohorts": cohorts}


async def _metric_churn(analytics: AnalyticsReader, params: ChurnParams) -> dict[str, Any]:
    end = _utc_now()
    prev_start = end - dt.timedelta(days=params.window_days * 2)
    prev_end = end - dt.timedelta(days=params.window_days)
    churned = await analytics.fetch_churn(prev_start, prev_end, prev_end, end)
    return {"churned_users": churned, "window_days": params.window_days}


async def _metric_churn_breakdown(
    analytics: AnalyticsReader, params: ChurnBreakdownParams
) -> dict[str, Any]:
    target_day = params.day or _date_days_ago(1)
    breakdown = await analytics.fetch_churn_breakdown(
        target_day, params.window_days, limit=params.limit
    )
    return {
        "day": target_day.isoformat(),
        "window_days": params.window_days,
        "breakdown": breakdown,
    }


async def _metric_sessions(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    end = _utc_now().date()
    start = end - dt.timedelta(days=params.days)
    session_series = await analytics.fetch_session_rollups(start, end)
    return {"session_series": session_series}


METRICS: dict[str, MetricDefinition] = {
    "overview": MetricDefinition(
        metric_id="overview",
        description="Overview metrics for the dashboard",
        params_model=DaysParams,
        handler=_metric_overview,
    ),
    "engagement": MetricDefinition(
        metric_id="engagement",
        description="Daily engagement and session metrics",
        params_model=DaysParams,
        handler=_metric_engagement,
    ),
    "search_quality": MetricDefinition(
        metric_id="search_quality",
        description="Search quality + satisfaction metrics",
        params_model=DaysParams,
        handler=_metric_search_quality,
    ),
    "content": MetricDefinition(
        metric_id="content",
        description="Content performance metrics",
        params_model=ContentParams,
        handler=_metric_content,
    ),
    "retention": MetricDefinition(
        metric_id="retention",
        description="Retention cohorts",
        params_model=DaysParams,
        handler=_metric_retention,
    ),
    "churn": MetricDefinition(
        metric_id="churn",
        description="Churn totals",
        params_model=ChurnParams,
        handler=_metric_churn,
    ),
    "churn_breakdown": MetricDefinition(
        metric_id="churn_breakdown",
        description="Churn breakdown by last event/route",
        params_model=ChurnBreakdownParams,
        handler=_metric_churn_breakdown,
    ),
    "sessions": MetricDefinition(
        metric_id="sessions",
        description="Session rollups",
        params_model=DaysParams,
        handler=_metric_sessions,
    ),
}


async def run_metric(
    metric_id: str,
    params: dict[str, Any],
    analytics: AnalyticsReader,
) -> Any:
    definition = METRICS.get(metric_id)
    if definition is None:
        raise MetricNotFoundError(metric_id)
    parsed = definition.params_model.model_validate(params)
    return await definition.handler(analytics, parsed)
