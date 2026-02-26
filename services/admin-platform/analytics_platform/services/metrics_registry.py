"""Metrics registry for admin analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

from local_pulse.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from local_pulse.admin_platform.analytics_platform.utils.dates import (
    date_days_ago,
    utc_now,
    week_start_utc,
)
from local_pulse.shared.settings import settings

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


class ReliabilityParams(BaseModel):
    days: int = Field(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS)
    limit: int = Field(20, ge=1, le=200)


class CostsParams(BaseModel):
    days: int = Field(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS)
    limit: int = Field(50, ge=1, le=200)
    gcp_preview_days: int | None = Field(None, ge=1, le=DASHBOARD_MAX_DAYS)
    openrouter_preview_days: int | None = Field(None, ge=1, le=DASHBOARD_MAX_DAYS)


class AcquisitionParams(BaseModel):
    days: int = Field(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS)
    limit: int = Field(50, ge=1, le=200)


class MetricNotFoundError(KeyError):
    """Raised when a metric id is not registered."""


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    description: str
    params_model: type[BaseModel]
    handler: Callable[[AnalyticsReader, BaseModel], Awaitable[Any]]


LatestDayStatus = Literal["available", "latest_day_unavailable", "latest_day_invalid"]


@dataclass(frozen=True)
class _LatestDayResolution:
    day: dt.date | None
    status: LatestDayStatus
    reason: str | None = None


@dataclass(frozen=True)
class MetricWindow:
    start_date: dt.date
    end_date: dt.date
    start_dt: dt.datetime
    end_dt: dt.datetime


def _parse_iso_date(value: str | dt.date | dt.datetime | None) -> dt.date | None:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if not isinstance(value, str):
        return None
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _build_day_window(days: int) -> MetricWindow:
    end_date = utc_now().date()
    start_date = end_date - dt.timedelta(days=days)
    start_dt = dt.datetime.combine(start_date, dt.time.min, tzinfo=dt.timezone.utc)
    end_dt = dt.datetime.combine(end_date, dt.time.min, tzinfo=dt.timezone.utc)
    return MetricWindow(start_date=start_date, end_date=end_date, start_dt=start_dt, end_dt=end_dt)


def _build_rolling_window(days: int) -> MetricWindow:
    end_dt = utc_now()
    start_dt = end_dt - dt.timedelta(days=days)
    return MetricWindow(
        start_date=start_dt.date(),
        end_date=end_dt.date(),
        start_dt=start_dt,
        end_dt=end_dt,
    )


def average_retention(cohorts: list[dict], key: str) -> float:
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
    window = _build_rolling_window(params.days)

    dau_series, mau, churn, retention_rows = await asyncio.gather(
        analytics.fetch_daily_engagement(window.start_date, window.end_date),
        analytics.fetch_mau(window.start_dt, window.end_dt),
        analytics.fetch_churn(
            prev_start=window.end_dt - dt.timedelta(days=14),
            prev_end=window.end_dt - dt.timedelta(days=7),
            curr_start=window.end_dt - dt.timedelta(days=7),
            curr_end=window.end_dt,
        ),
        analytics.fetch_retention(window.start_dt, window.end_dt),
    )
    retention_d7 = average_retention(retention_rows, "d7")

    return {
        "mau": mau,
        "churned_users": churn,
        "retention_d7": retention_d7,
        "dau_series": dau_series,
    }


async def _metric_engagement(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    window = _build_day_window(params.days)
    series, wau_series, session_series, weekday_series, hour_series = await asyncio.gather(
        analytics.fetch_daily_engagement(window.start_date, window.end_date),
        analytics.fetch_wau_series(window.start_date, window.end_date),
        analytics.fetch_session_rollups(window.start_date, window.end_date),
        analytics.fetch_engagement_by_weekday(window.start_dt, window.end_dt),
        analytics.fetch_engagement_by_hour(window.start_dt, window.end_dt),
    )
    mau = await analytics.fetch_mau(
        window.start_dt,
        window.end_dt,
    )
    return {
        "series": series,
        "wau_series": wau_series,
        "mau": mau,
        "session_series": session_series,
        "engagement_by_weekday": weekday_series,
        "engagement_by_hour": hour_series,
    }


async def _metric_search_quality(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    window = _build_day_window(params.days)
    quality_daily, satisfaction_daily = await asyncio.gather(
        analytics.fetch_search_quality_daily(window.start_date, window.end_date),
        analytics.fetch_search_satisfaction_daily(window.start_date, window.end_date),
    )
    top_day = date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=50)
    return {
        "quality_daily": quality_daily,
        "satisfaction_daily": satisfaction_daily,
        "top_queries": top_queries,
    }


async def _metric_content(analytics: AnalyticsReader, params: ContentParams) -> dict[str, Any]:
    target_day = params.day or date_days_ago(1)
    daily = await analytics.fetch_content_daily(target_day, limit=params.limit)
    week_start = week_start_utc(target_day)
    top_posters = await analytics.fetch_top_posters(week_start, limit=params.limit)
    return {
        "day": target_day.isoformat(),
        "daily": daily,
        "top_posters": top_posters,
    }


async def _metric_retention(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    window = _build_rolling_window(params.days)
    cohorts = await analytics.fetch_retention(window.start_dt, window.end_dt)
    return {"cohorts": cohorts}


async def _metric_churn(analytics: AnalyticsReader, params: ChurnParams) -> dict[str, Any]:
    end = utc_now()
    prev_start = end - dt.timedelta(days=params.window_days * 2)
    prev_end = end - dt.timedelta(days=params.window_days)
    churned = await analytics.fetch_churn(prev_start, prev_end, prev_end, end)
    return {"churned_users": churned, "window_days": params.window_days}


async def _metric_churn_breakdown(
    analytics: AnalyticsReader, params: ChurnBreakdownParams
) -> dict[str, Any]:
    target_day = params.day or date_days_ago(1)
    breakdown = await analytics.fetch_churn_breakdown(
        target_day, params.window_days, limit=params.limit
    )
    return {
        "day": target_day.isoformat(),
        "window_days": params.window_days,
        "breakdown": breakdown,
    }


async def _metric_sessions(analytics: AnalyticsReader, params: DaysParams) -> dict[str, Any]:
    window = _build_day_window(params.days)
    session_series = await analytics.fetch_session_rollups(window.start_date, window.end_date)
    return {"session_series": session_series}


async def _metric_reliability(
    analytics: AnalyticsReader, params: ReliabilityParams
) -> dict[str, Any]:
    window = _build_day_window(params.days)
    series = await analytics.fetch_sentry_project_stats(window.start_date, window.end_date)
    latest_day = _resolve_latest_day(series)
    top_issues: list[dict[str, Any]] = []
    if latest_day.day is not None:
        top_issues = await analytics.fetch_sentry_top_issues(latest_day.day, limit=params.limit)
    latest = series[-1] if series else {"error_events_count": 0, "transaction_events_count": 0}
    return {
        "series": series,
        "top_issues": top_issues,
        "latest_day": latest_day.day.isoformat() if latest_day.day else None,
        "latest_day_status": latest_day.status,
        "latest_day_reason": latest_day.reason,
        "latest_errors": latest.get("error_events_count", 0),
        "latest_transactions": latest.get("transaction_events_count", 0),
    }


async def _metric_costs(analytics: AnalyticsReader, params: CostsParams) -> dict[str, Any]:
    window = _build_day_window(params.days)
    costs_daily, costs_by_vendor, engagement = await asyncio.gather(
        analytics.fetch_costs_daily(window.start_date, window.end_date),
        analytics.fetch_costs_daily_by_vendor(window.start_date, window.end_date),
        analytics.fetch_daily_engagement(window.start_date, window.end_date),
    )
    engagement_map = {row.get("day"): row.get("active_users", 0) for row in engagement}
    costs_by_day_vendor = _build_costs_by_day_vendor(costs_by_vendor)
    series, series_by_type = _build_cost_series(
        costs_daily=costs_daily,
        costs_by_day_vendor=costs_by_day_vendor,
        engagement_map=engagement_map,
    )
    latest_day = _resolve_latest_day(costs_daily)
    target_day = latest_day.day
    breakdown: list[dict[str, Any]] = []
    openrouter_usage: list[dict[str, Any]] = []
    gcp_export_preview: list[dict[str, Any]] = []
    openrouter_calls: list[dict[str, Any]] = []
    if target_day is not None:
        gcp_export_preview_task = _build_gcp_preview_task(analytics, target_day, params)
        openrouter_usage_task = _build_openrouter_usage_task(analytics, target_day, params)

        breakdown, openrouter_usage, gcp_export_preview = await asyncio.gather(
            analytics.fetch_costs_breakdown(target_day, limit=params.limit),
            openrouter_usage_task,
            gcp_export_preview_task,
        )
        openrouter_start, openrouter_end = _resolve_openrouter_call_window(
            window.start_date,
            window.end_date,
            target_day,
            params.openrouter_preview_days,
        )

        openrouter_calls = await analytics.fetch_openrouter_calls(
            openrouter_start, openrouter_end, limit=min(params.limit * 4, 200)
        )
    return {
        "series": series,
        "series_by_type": series_by_type,
        "breakdown": breakdown,
        "openrouter_usage": openrouter_usage,
        "openrouter_calls": openrouter_calls,
        "gcp_export_preview": gcp_export_preview,
        "latest_day": latest_day.day.isoformat() if latest_day.day else None,
        "latest_day_status": latest_day.status,
        "latest_day_reason": latest_day.reason,
    }


def _sum_costs_for_vendors(vendor_costs: dict[str, float], vendors: set[str]) -> float:
    total = 0.0
    for vendor in vendors:
        total += float(vendor_costs.get(vendor, 0.0) or 0.0)
    return total


def _build_costs_by_day_vendor(
    costs_by_vendor: list[dict[str, Any]],
) -> dict[str, dict[str, float]]:
    by_day: dict[str, dict[str, float]] = {}
    for row in costs_by_vendor:
        day = row.get("day")
        vendor = row.get("vendor")
        if not day or not vendor:
            continue
        by_day.setdefault(day, {})
        by_day[day][vendor] = by_day[day].get(vendor, 0.0) + float(row.get("cost_usd") or 0.0)
    return by_day


def _build_cost_series(
    *,
    costs_daily: list[dict[str, Any]],
    costs_by_day_vendor: dict[str, dict[str, float]],
    engagement_map: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    series: list[dict[str, Any]] = []
    series_by_type: list[dict[str, Any]] = []
    for row in costs_daily:
        day = row.get("day")
        dau = engagement_map.get(day, 0) or 0
        cost = float(row.get("cost_usd") or 0)
        vendor_costs = costs_by_day_vendor.get(day, {})
        dev_cost = _sum_costs_for_vendors(vendor_costs, {"openai", "cursor"})
        infra_cost = _sum_costs_for_vendors(vendor_costs, {"supabase", "openrouter", "gcp"})
        other_cost = max(0.0, sum(vendor_costs.values()) - dev_cost - infra_cost)
        series.append(
            {
                "day": day,
                "cost_usd": cost,
                "dau": dau,
                "cost_per_dau": cost / dau if dau else 0,
            }
        )
        series_by_type.append(
            {
                "day": day,
                "dau": dau,
                "dev_cost_usd": dev_cost,
                "infra_cost_usd": infra_cost,
                "other_cost_usd": other_cost,
            }
        )
    return series, series_by_type


def _build_gcp_preview_task(
    analytics: AnalyticsReader,
    target_day: dt.date,
    params: CostsParams,
) -> Awaitable[list[dict[str, Any]]]:
    preview_days = params.gcp_preview_days
    if preview_days and preview_days > 1:
        preview_end = target_day
        preview_start = preview_end - dt.timedelta(days=preview_days - 1)
        return analytics.fetch_gcp_costs_preview_range(
            preview_start, preview_end, limit=params.limit
        )
    return analytics.fetch_gcp_costs_preview(target_day, limit=params.limit)


def _build_openrouter_usage_task(
    analytics: AnalyticsReader,
    target_day: dt.date,
    params: CostsParams,
) -> Awaitable[list[dict[str, Any]]]:
    if params.openrouter_preview_days and params.openrouter_preview_days > 1:
        openrouter_start = target_day - dt.timedelta(days=params.openrouter_preview_days - 1)
        openrouter_end = target_day
        return analytics.fetch_openrouter_usage_range(
            openrouter_start, openrouter_end, limit=params.limit
        )
    return analytics.fetch_openrouter_usage(target_day, limit=params.limit)


def _resolve_openrouter_call_window(
    default_start: dt.date,
    default_end: dt.date,
    target_day: dt.date,
    preview_days: int | None,
) -> tuple[dt.date, dt.date]:
    if preview_days and preview_days > 0:
        preview_start = target_day - dt.timedelta(days=preview_days - 1)
        preview_end = target_day + dt.timedelta(days=1)
        return preview_start, preview_end
    return default_start, default_end


async def _metric_acquisition(
    analytics: AnalyticsReader, params: AcquisitionParams
) -> dict[str, Any]:
    window = _build_day_window(params.days)
    series = await analytics.fetch_ga_acquisition_daily(window.start_date, window.end_date)
    latest_day = _resolve_latest_day(series)
    channels: list[dict[str, Any]] = []
    geo_device: list[dict[str, Any]] = []
    if latest_day.day is not None:
        channels, geo_device = await asyncio.gather(
            analytics.fetch_ga_acquisition_channels(latest_day.day, limit=params.limit),
            analytics.fetch_ga_geo_device(latest_day.day, limit=params.limit),
        )
    return {
        "series": series,
        "top_channels": channels,
        "geo_device": geo_device,
        "latest_day": latest_day.day.isoformat() if latest_day.day else None,
        "latest_day_status": latest_day.status,
        "latest_day_reason": latest_day.reason,
    }


def _resolve_latest_day(series: list[dict[str, Any]]) -> _LatestDayResolution:
    if not series:
        return _LatestDayResolution(
            day=None,
            status="latest_day_unavailable",
            reason="series_empty",
        )

    raw_day = series[-1].get("day")
    if not isinstance(raw_day, (str, dt.date, dt.datetime)):
        return _LatestDayResolution(
            day=None,
            status="latest_day_invalid",
            reason="latest_day_unsupported_type",
        )

    parsed_day = _parse_iso_date(raw_day)
    if parsed_day is None:
        return _LatestDayResolution(
            day=None,
            status="latest_day_invalid",
            reason=f"latest_day_invalid_iso:{raw_day}",
        )
    return _LatestDayResolution(day=parsed_day, status="available")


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
    "reliability": MetricDefinition(
        metric_id="reliability",
        description="Sentry reliability metrics",
        params_model=ReliabilityParams,
        handler=_metric_reliability,
    ),
    "costs": MetricDefinition(
        metric_id="costs",
        description="FinOps cost metrics",
        params_model=CostsParams,
        handler=_metric_costs,
    ),
    "acquisition": MetricDefinition(
        metric_id="acquisition",
        description="GA4 acquisition metrics",
        params_model=AcquisitionParams,
        handler=_metric_acquisition,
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
