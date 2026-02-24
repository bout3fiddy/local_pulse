"""Admin analytics API routes."""

from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError

from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from apps.admin_platform.analytics_platform.services.database_monitor_service import (
    DatabaseMonitorService,
)
from apps.admin_platform.analytics_platform.services.external_ingest_service import (
    ExternalIngestResult,
    ExternalIngestService,
)
from apps.admin_platform.analytics_platform.services.metrics_registry import (
    CHURN_MAX_DAYS,
    DASHBOARD_MAX_DAYS,
    DASHBOARD_MIN_DAYS,
    MetricNotFoundError,
    average_retention,
    run_metric,
)
from apps.admin_platform.analytics_platform.services.sentry_ingest_service import (
    SentryTraceError,
    fetch_issue_latest_event,
)
from apps.admin_platform.analytics_platform.services.sync_service import AnalyticsSyncService
from apps.admin_platform.analytics_platform.utils.dates import (
    date_days_ago,
    utc_now,
    week_start_utc,
)
from apps.admin_platform.api.auth import require_admin_user
from apps.admin_platform.api.dependencies import (
    get_analytics_reader,
    get_database_monitor_service,
    get_external_ingest_service,
    get_sync_service,
)
from apps.admin_platform.models import (
    AcquisitionResponse,
    AnalyticsSummaryResponse,
    AnalyticsSyncResponse,
    ChurnBreakdownResponse,
    ChurnResponse,
    ContentResponse,
    CostsResponse,
    DatabaseSummaryResponse,
    EngagementResponse,
    ExceptionValueModel,
    ExternalIngestResponse,
    FunnelResponse,
    MetricRunRequest,
    MetricRunResponse,
    OverviewResponse,
    ReliabilityResponse,
    RetentionResponse,
    SearchQualityResponse,
    SentryIssueTraceResponse,
    StacktraceFrameModel,
)

router = APIRouter()
ADMIN_USER_DEP = Depends(require_admin_user)
ANALYTICS_READER_DEP = Depends(get_analytics_reader)
SYNC_SERVICE_DEP = Depends(get_sync_service)
EXTERNAL_INGEST_DEP = Depends(get_external_ingest_service)
DATABASE_MONITOR_DEP = Depends(get_database_monitor_service)
CONTENT_DAY_QUERY = Query(None)
CONTENT_LIMIT_QUERY = Query(50, ge=1, le=200)
CHURN_BREAKDOWN_DAY_QUERY = Query(None)
CHURN_BREAKDOWN_LIMIT_QUERY = Query(25, ge=1, le=200)
RELIABILITY_LIMIT_QUERY = Query(20, ge=1, le=200)
COSTS_LIMIT_QUERY = Query(50, ge=1, le=200)
ACQUISITION_LIMIT_QUERY = Query(50, ge=1, le=200)
EXTERNAL_INGEST_DAY_QUERY = Query(None)


async def _run_metric_or_422(
    metric_id: str,
    params: dict[str, Any],
    analytics: AnalyticsReader,
) -> Any:
    try:
        return await run_metric(metric_id, params, analytics)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc


def _serialize_external_ingest_result(result: ExternalIngestResult) -> dict[str, Any]:
    """Serialize ExternalIngestResult without dataclasses.asdict deep-copy pitfalls."""
    return {
        "day": result.day.isoformat(),
        "sentry_project_rows": result.sentry_project_rows,
        "sentry_issue_rows": result.sentry_issue_rows,
        "gcp_cost_rows": result.gcp_cost_rows,
        "openrouter_usage_rows": result.openrouter_usage_rows,
        "finance_cost_rows": result.finance_cost_rows,
        "ga_acquisition_rows": result.ga_acquisition_rows,
        "ga_geo_rows": result.ga_geo_rows,
        "degraded": result.degraded,
        "degraded_services": list(result.degraded_services),
        "degraded_reasons": dict(result.degraded_reasons),
    }


@router.get("/api/analytics/overview", response_model=OverviewResponse)
async def get_overview(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> OverviewResponse:
    data = await _run_metric_or_422("overview", {"days": days}, analytics)
    return OverviewResponse(**data)


@router.get("/api/analytics/engagement", response_model=EngagementResponse)
async def get_engagement(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> EngagementResponse:
    data = await _run_metric_or_422("engagement", {"days": days}, analytics)
    return EngagementResponse(**data)


@router.get("/api/analytics/search-quality", response_model=SearchQualityResponse)
async def get_search_quality(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> SearchQualityResponse:
    data = await _run_metric_or_422("search_quality", {"days": days}, analytics)
    return SearchQualityResponse(**data)


@router.get("/api/analytics/content", response_model=ContentResponse)
async def get_content(
    day: dt.date | None = CONTENT_DAY_QUERY,
    limit: int = CONTENT_LIMIT_QUERY,
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> ContentResponse:
    data = await _run_metric_or_422("content", {"day": day, "limit": limit}, analytics)
    return ContentResponse(**data)


@router.get("/api/analytics/funnels", response_model=FunnelResponse)
async def get_funnels(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> FunnelResponse:
    end = utc_now()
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
    data = await _run_metric_or_422("retention", {"days": days}, analytics)
    return RetentionResponse(**data)


@router.get("/api/analytics/churn", response_model=ChurnResponse)
async def get_churn(
    window_days: int = Query(7, ge=3, le=CHURN_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> ChurnResponse:
    data = await _run_metric_or_422("churn", {"window_days": window_days}, analytics)
    return ChurnResponse(**data)


@router.get("/api/analytics/churn-breakdown", response_model=ChurnBreakdownResponse)
async def get_churn_breakdown(
    window_days: int = Query(7, ge=3, le=CHURN_MAX_DAYS),
    day: dt.date | None = CHURN_BREAKDOWN_DAY_QUERY,
    limit: int = CHURN_BREAKDOWN_LIMIT_QUERY,
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> ChurnBreakdownResponse:
    data = await _run_metric_or_422(
        "churn_breakdown",
        {"window_days": window_days, "day": day, "limit": limit},
        analytics,
    )
    return ChurnBreakdownResponse(**data)


@router.get("/api/analytics/reliability", response_model=ReliabilityResponse)
async def get_reliability(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    limit: int = RELIABILITY_LIMIT_QUERY,
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> ReliabilityResponse:
    data = await _run_metric_or_422("reliability", {"days": days, "limit": limit}, analytics)
    return ReliabilityResponse(**data)


@router.get("/api/analytics/sentry/issue/{issue_id}/trace", response_model=SentryIssueTraceResponse)
async def get_sentry_issue_trace(
    issue_id: str,
    _user: dict = ADMIN_USER_DEP,
) -> SentryIssueTraceResponse:
    """Fetch the latest event trace for a Sentry issue."""
    try:
        trace = await fetch_issue_latest_event(issue_id)
    except SentryTraceError as exc:
        status = exc.status_code or 500
        raise HTTPException(status_code=status, detail=str(exc)) from exc

    return SentryIssueTraceResponse(
        issue_id=trace.issue_id,
        event_id=trace.event_id,
        title=trace.title,
        message=trace.message,
        platform=trace.platform,
        timestamp=trace.timestamp,
        exceptions=[
            ExceptionValueModel(
                type=exc.type,
                value=exc.value,
                frames=[
                    StacktraceFrameModel(
                        filename=f.filename,
                        function=f.function,
                        lineno=f.lineno,
                        colno=f.colno,
                        context_line=f.context_line,
                        pre_context=f.pre_context,
                        post_context=f.post_context,
                        in_app=f.in_app,
                    )
                    for f in exc.frames
                ],
            )
            for exc in trace.exceptions
        ],
        tags=trace.tags,
        contexts=trace.contexts,
    )


@router.get("/api/analytics/costs", response_model=CostsResponse)
async def get_costs(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    gcp_preview_days: int | None = Query(None, ge=1, le=DASHBOARD_MAX_DAYS),
    openrouter_preview_days: int | None = Query(None, ge=1, le=DASHBOARD_MAX_DAYS),
    limit: int = COSTS_LIMIT_QUERY,
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> CostsResponse:
    data = await _run_metric_or_422(
        "costs",
        {
            "days": days,
            "limit": limit,
            "gcp_preview_days": gcp_preview_days,
            "openrouter_preview_days": openrouter_preview_days,
        },
        analytics,
    )
    return CostsResponse(**data)


@router.get("/api/analytics/database/summary", response_model=DatabaseSummaryResponse)
async def get_database_summary(
    *,
    force: bool = Query(default=False),
    _user: dict = ADMIN_USER_DEP,
    database_monitor: DatabaseMonitorService = DATABASE_MONITOR_DEP,
) -> DatabaseSummaryResponse:
    data = await database_monitor.fetch_summary(force_refresh=force)
    return DatabaseSummaryResponse(**data)


@router.get("/api/analytics/acquisition", response_model=AcquisitionResponse)
async def get_acquisition(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    limit: int = ACQUISITION_LIMIT_QUERY,
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> AcquisitionResponse:
    data = await _run_metric_or_422("acquisition", {"days": days, "limit": limit}, analytics)
    return AcquisitionResponse(**data)


@router.get("/api/analytics/summary", response_model=AnalyticsSummaryResponse)
async def get_summary(
    days: int = Query(30, ge=DASHBOARD_MIN_DAYS, le=DASHBOARD_MAX_DAYS),
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> AnalyticsSummaryResponse:
    end = utc_now()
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
    retention_d7 = average_retention(retention_rows, "d7")

    latest_day = daily[-1]["day"] if daily else None
    dau_value = daily[-1]["active_users"] if daily else 0
    wau_value = wau_series[-1]["wau"] if wau_series else 0

    top_day = date_days_ago(1)
    top_queries = await analytics.fetch_top_queries(top_day, limit=10)
    week_start = week_start_utc(date_days_ago(1))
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


@router.post("/api/analytics/metrics/run", response_model=MetricRunResponse)
async def run_metric_route(
    request: MetricRunRequest,
    _user: dict = ADMIN_USER_DEP,
    analytics: AnalyticsReader = ANALYTICS_READER_DEP,
) -> MetricRunResponse:
    try:
        data = await _run_metric_or_422(request.metric_id, request.params, analytics)
    except MetricNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Metric not found: {exc.args[0]}") from exc
    return MetricRunResponse(metric_id=request.metric_id, data=data)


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


@router.post("/api/analytics/ingest", response_model=ExternalIngestResponse)
async def trigger_external_ingest(
    day: dt.date | None = EXTERNAL_INGEST_DAY_QUERY,
    _user: dict = ADMIN_USER_DEP,
    ingest_service: ExternalIngestService = EXTERNAL_INGEST_DEP,
) -> ExternalIngestResponse:
    started_at = utc_now()
    try:
        result = await ingest_service.run_external_ingests(day)
    except Exception as exc:  # noqa: BLE001 - surface error to caller
        finished_at = utc_now()
        raise HTTPException(
            status_code=502,
            detail={
                "status": "failed",
                "day": day.isoformat() if day else None,
                "started_at": started_at.isoformat(),
                "finished_at": finished_at.isoformat(),
                "error_code": "external_ingest_failed",
                "error_message": str(exc),
                "retryable": True,
                "retry_hint": "Retry the same request after upstream dependencies recover.",
            },
        ) from exc
    finished_at = utc_now()
    result_payload = _serialize_external_ingest_result(result)
    return ExternalIngestResponse(
        status="success",
        day=result.day.isoformat(),
        started_at=started_at,
        finished_at=finished_at,
        result=result_payload,
    )
