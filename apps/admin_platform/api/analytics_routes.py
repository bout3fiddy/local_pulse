"""Admin analytics API routes."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query

from apps.admin_platform.api.auth import require_admin_user
from apps.admin_platform.database import db
from apps.admin_platform.models import (
    AnalyticsSummaryResponse,
    ChurnResponse,
    ContentResponse,
    EngagementResponse,
    FunnelResponse,
    OverviewResponse,
    RetentionResponse,
    SearchQualityResponse,
)

router = APIRouter()
ADMIN_USER_DEP = Depends(require_admin_user)


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _date_days_ago(days: int) -> dt.date:
    return (_utc_now() - dt.timedelta(days=days)).date()


def _datetime_days_ago(days: int) -> dt.datetime:
    return _utc_now() - dt.timedelta(days=days)


@router.get("/api/analytics/overview", response_model=OverviewResponse)
async def get_overview(
    days: int = Query(30, ge=7, le=90),
    _user: dict = ADMIN_USER_DEP,
) -> OverviewResponse:
    analytics = db.analytics()
    end = _utc_now()
    start = end - dt.timedelta(days=days)

    dau_series = await analytics.fetch_daily_engagement(start.date(), end.date())
    mau = await analytics.fetch_mau(start, end)

    churn = await analytics.fetch_churn(
        prev_start=end - dt.timedelta(days=14),
        prev_end=end - dt.timedelta(days=7),
        curr_start=end - dt.timedelta(days=7),
        curr_end=end,
    )

    retention_rows = await analytics.fetch_retention(start, end)
    retention_d7 = _average_retention(retention_rows, "d7")

    return OverviewResponse(
        mau=mau,
        churned_users=churn,
        retention_d7=retention_d7,
        dau_series=dau_series,
    )


@router.get("/api/analytics/engagement", response_model=EngagementResponse)
async def get_engagement(
    days: int = Query(30, ge=7, le=90),
    _user: dict = ADMIN_USER_DEP,
) -> EngagementResponse:
    analytics = db.analytics()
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
    days: int = Query(30, ge=7, le=90),
    _user: dict = ADMIN_USER_DEP,
) -> SearchQualityResponse:
    analytics = db.analytics()
    end = _utc_now().date()
    start = end - dt.timedelta(days=days)
    daily = await analytics.fetch_daily_engagement(start, end)

    top_day = _date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=50)

    return SearchQualityResponse(daily=daily, top_queries=top_queries)


@router.get("/api/analytics/content", response_model=ContentResponse)
async def get_content(
    _user: dict = ADMIN_USER_DEP,
) -> ContentResponse:
    analytics = db.analytics()
    week_start = _week_start_utc(_date_days_ago(1))
    top_posters = await analytics.fetch_top_posters(week_start, limit=50)
    return ContentResponse(top_posters=top_posters)


@router.get("/api/analytics/funnels", response_model=FunnelResponse)
async def get_funnels(
    days: int = Query(30, ge=7, le=90),
    _user: dict = ADMIN_USER_DEP,
) -> FunnelResponse:
    analytics = db.analytics()
    end = _utc_now()
    start = end - dt.timedelta(days=days)
    search_view_like = await analytics.fetch_funnel_search_view_like(start, end)
    upload = await analytics.fetch_funnel_upload(start, end)
    return FunnelResponse(search_view_like=search_view_like, upload=upload)


@router.get("/api/analytics/retention", response_model=RetentionResponse)
async def get_retention(
    days: int = Query(30, ge=7, le=90),
    _user: dict = ADMIN_USER_DEP,
) -> RetentionResponse:
    analytics = db.analytics()
    end = _utc_now()
    start = end - dt.timedelta(days=days)
    cohorts = await analytics.fetch_retention(start, end)
    return RetentionResponse(cohorts=cohorts)


@router.get("/api/analytics/churn", response_model=ChurnResponse)
async def get_churn(
    window_days: int = Query(7, ge=3, le=30),
    _user: dict = ADMIN_USER_DEP,
) -> ChurnResponse:
    analytics = db.analytics()
    end = _utc_now()
    prev_start = end - dt.timedelta(days=window_days * 2)
    prev_end = end - dt.timedelta(days=window_days)
    churned = await analytics.fetch_churn(prev_start, prev_end, prev_end, end)
    return ChurnResponse(churned_users=churned, window_days=window_days)


@router.get("/api/analytics/summary", response_model=AnalyticsSummaryResponse)
async def get_summary(
    days: int = Query(30, ge=7, le=90),
    _user: dict = ADMIN_USER_DEP,
) -> AnalyticsSummaryResponse:
    analytics = db.analytics()
    end = _utc_now()
    start = end - dt.timedelta(days=days)

    daily = await analytics.fetch_daily_engagement(start.date(), end.date())
    wau_series = await analytics.fetch_wau_series(start.date(), end.date())
    mau = await analytics.fetch_mau(start, end)
    churned = await analytics.fetch_churn(
        prev_start=end - dt.timedelta(days=14),
        prev_end=end - dt.timedelta(days=7),
        curr_start=end - dt.timedelta(days=7),
        curr_end=end,
    )
    retention_rows = await analytics.fetch_retention(start, end)
    retention_d7 = _average_retention(retention_rows, "d7")

    latest_day = daily[-1]["day"] if daily else None
    dau_value = daily[-1]["active_users"] if daily else 0
    wau_value = wau_series[-1]["wau"] if wau_series else 0

    top_day = _date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=10)
    week_start = _week_start_utc(_date_days_ago(1))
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


def _week_start_utc(day: dt.date) -> dt.date:
    weekday = day.weekday()
    return day - dt.timedelta(days=weekday)


def _average_retention(cohorts: list[dict], key: str) -> float:
    ratios: list[float] = []
    for cohort in cohorts:
        size = cohort.get("cohort_size") or 0
        retained = cohort.get(key) or 0
        if size:
            ratios.append(retained / size)
    if not ratios:
        return 0.0
    return sum(ratios) / len(ratios)
