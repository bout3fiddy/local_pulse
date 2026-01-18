"""Admin analytics API routes."""

from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import asdict

from fastapi import APIRouter, Depends, Query

from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from apps.admin_platform.analytics_platform.services.sync_service import AnalyticsSyncService
from apps.admin_platform.analytics_platform.utils.dates import week_start_utc
from apps.admin_platform.api.auth import require_admin_user
from apps.admin_platform.api.dependencies import get_analytics_reader, get_sync_service
from apps.admin_platform.models import (
    AnalyticsSummaryResponse,
    AnalyticsSyncResponse,
    ChurnResponse,
    ContentResponse,
    EngagementResponse,
    FunnelResponse,
    OverviewResponse,
    RetentionResponse,
    SearchQualityResponse,
)
from apps.shared.settings import settings

router = APIRouter()
ADMIN_USER_DEP = Depends(require_admin_user)
ANALYTICS_READER_DEP = Depends(get_analytics_reader)
SYNC_SERVICE_DEP = Depends(get_sync_service)
DASHBOARD_MIN_DAYS = settings.analytics_dashboard_min_days
DASHBOARD_MAX_DAYS = min(
    settings.analytics_dashboard_max_days, settings.analytics_raw_retention_days
)
CHURN_MAX_DAYS = min(
    settings.analytics_churn_window_max_days,
    max(3, settings.analytics_raw_retention_days // 2),
)


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _date_days_ago(days: int) -> dt.date:
    return (_utc_now() - dt.timedelta(days=days)).date()


def _datetime_days_ago(days: int) -> dt.datetime:
    return _utc_now() - dt.timedelta(days=days)


@router.get("/api/analytics/overview", response_model=OverviewResponse)
async def get_overview(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> OverviewResponse:
    end = _utc_now()
    start = end - dt.timedelta(days=days)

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

    return OverviewResponse(
        mau=mau,
        churned_users=churn,
        retention_d7=retention_d7,
        dau_series=dau_series,
    )


@router.get("/api/analytics/engagement", response_model=EngagementResponse)
async def get_engagement(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> EngagementResponse:
    end = _utc_now().date()
    start = end - dt.timedelta(days=days)
    series = await analytics.fetch_daily_engagement(start, end)
    wau_series = await analytics.fetch_wau_series(start, end)
    mau = await analytics.fetch_mau(
        dt.datetime.combine(start, dt.time.min, tzinfo=dt.timezone.utc),
        dt.datetime.combine(end, dt.time.min, tzinfo=dt.timezone.utc),
    )
    return EngagementResponse(series=series, wau_series=wau_series, mau=mau)


@router.get("/api/analytics/search-quality", response_model=SearchQualityResponse)
async def get_search_quality(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> SearchQualityResponse:
    end = _utc_now().date()
    start = end - dt.timedelta(days=days)
    daily = await analytics.fetch_daily_engagement(start, end)

    top_day = _date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=50)

    return SearchQualityResponse(daily=daily, top_queries=top_queries)


@router.get("/api/analytics/content", response_model=ContentResponse)
async def get_content(
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> ContentResponse:
    week_start = week_start_utc(_date_days_ago(1))
    top_posters = await analytics.fetch_top_posters(week_start, limit=50)
    return ContentResponse(top_posters=top_posters)


@router.get("/api/analytics/funnels", response_model=FunnelResponse)
async def get_funnels(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> FunnelResponse:
    end = _utc_now()
    start = end - dt.timedelta(days=days)
    search_view_like = await analytics.fetch_funnel_search_view_like(start, end)
    upload = await analytics.fetch_funnel_upload(start, end)
    return FunnelResponse(search_view_like=search_view_like, upload=upload)


@router.get("/api/analytics/retention", response_model=RetentionResponse)
async def get_retention(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> RetentionResponse:
    end = _utc_now()
    start = end - dt.timedelta(days=days)
    cohorts = await analytics.fetch_retention(start, end)
    return RetentionResponse(cohorts=cohorts)


@router.get("/api/analytics/churn", response_model=ChurnResponse)
async def get_churn(
    window_days: int = Query(7, ge=3, le=CHURN_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> ChurnResponse:
    end = _utc_now()
    prev_start = end - dt.timedelta(days=window_days * 2)
    prev_end = end - dt.timedelta(days=window_days)
    churned = await analytics.fetch_churn(prev_start, prev_end, prev_end, end)
    return ChurnResponse(churned_users=churned, window_days=window_days)


@router.get("/api/analytics/summary", response_model=AnalyticsSummaryResponse)
async def get_summary(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> AnalyticsSummaryResponse:
    end = _utc_now()
    start = end - dt.timedelta(days=days)

    daily, wau_series, mau, churned, retention_rows = await asyncio.gather(
        analytics.fetch_daily_engagement(start.date(), end.date()),
        analytics.fetch_wau_series(start.date(), end.date()),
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

    latest_day = daily[-1]["day"] if daily else None
    dau_value = daily[-1]["active_users"] if daily else 0
    wau_value = wau_series[-1]["wau"] if wau_series else 0

    top_day = _date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=10)
    week_start = week_start_utc(_date_days_ago(1))
    top_posters = await analytics.fetch_top_posters(week_start, limit=10)

    return AnalyticsSummaryResponse(
        window_days=days,
        latest_day=latest_day,
        dau=dau_value,
        wau=wau_value,
        mau=mau,
        churned_users=churned,
        retention_d7=retention_d7,
        top_queries=top_queries,
        top_posters=top_posters,
    )


@router.get("/api/analytics/sync", response_model=AnalyticsSyncResponse)
async def get_sync_status(
    _user: dict = ADMIN_USER_DEP,
    sync_service: AnalyticsSyncService = SYNC_SERVICE_DEP,
) -> AnalyticsSyncResponse:
    state = await sync_service.get_state()
    return AnalyticsSyncResponse(**asdict(state))


@router.post("/api/analytics/sync", response_model=AnalyticsSyncResponse)
async def trigger_sync(
    _user: dict = ADMIN_USER_DEP,
    sync_service: AnalyticsSyncService = SYNC_SERVICE_DEP,
) -> AnalyticsSyncResponse:
    state = await sync_service.trigger_sync(requested_by=_user.get("email"))
    return AnalyticsSyncResponse(**asdict(state))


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
