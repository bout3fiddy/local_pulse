"""Pydantic models for admin analytics API."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DailyEngagementPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    active_users: int = 0
    searches: int = 0
    views: int = 0
    likes: int = 0
    total_searches: int = 0
    zero_result_searches: int = 0


class WeeklyActivePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    wau: int = 0


class SessionRollupPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    sessions: int = 0
    avg_session_length_sec: float = 0.0
    p50_session_length_sec: float = 0.0
    actions_per_session: float = 0.0
    searches_per_session: float = 0.0
    views_per_session: float = 0.0
    view_to_like_rate: float = 0.0


class EngagementWeekdayPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    weekday: int
    active_users: int = 0
    engagements: int = 0


class EngagementHourPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    hour: int
    active_users: int = 0
    engagements: int = 0


class SearchQualityPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    total_searches: int = 0
    zero_result_rate: float = 0.0
    error_rate: float = 0.0
    search_to_view_conversion: float = 0.0
    search_repeats_rate: float = 0.0
    time_to_first_view_p50: float = 0.0


class SearchSatisfactionPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    searches_count: int = 0
    views_within_10m: int = 0
    likes_within_10m: int = 0
    satisfaction_score: float = 0.0


class ContentEventMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    description: str | None = None
    event_datetime: dt.datetime | None = None
    event_datetimes: list[dt.datetime] | None = None
    location: str | None = None
    event_page_url: str | None = None
    website_url: str | None = None
    ticketing_url: str | None = None
    user_provided_url: str | None = None
    poster_text: str | None = None
    poster_status: str | None = None
    overall_theme: str | None = None
    visual_style: str | None = None
    atmosphere: str | None = None
    region: str | None = None
    is_cancelled: bool = False
    is_sold_out: bool = False
    is_postponed: bool = False


class ContentDailyPoint(ContentEventMetadata):
    day: str
    poster_id: str
    views: int = 0
    likes: int = 0
    view_to_like_rate: float = 0.0
    unique_viewers: int = 0


class ContentTopPosterPoint(ContentEventMetadata):
    week_start: str
    poster_id: str
    views: int = 0
    likes: int = 0
    unique_viewers: int = 0


class ChurnBreakdownPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    churn_window_days: int
    last_event_name: str
    last_route: str
    count_users: int = 0


class SentryProjectStatPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    error_events_count: int = 0
    transaction_events_count: int = 0


class SentryIssuePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    issue_id: str
    project_slug: str
    title: str
    count: int = 0
    first_seen: str | None = None
    last_seen: str | None = None
    is_unresolved: bool = True
    # Enhanced fields for better dashboard UX
    permalink: str | None = None  # Direct link to issue in Sentry
    short_id: str | None = None  # Human-readable ID (e.g., PROJECT-123)
    level: str | None = None  # Severity: fatal, error, warning, info
    culprit: str | None = None  # Function/location causing the error
    platform: str | None = None  # python, javascript, etc.
    user_count: int = 0  # Number of affected users
    type: str | None = None  # Issue type: error, csp, etc.


class CostDailyPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    cost_usd: float = 0.0
    dau: int = 0
    cost_per_dau: float = 0.0


class CostBreakdownPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    vendor: str
    service: str
    cost_usd: float = 0.0
    currency: str = "USD"
    metadata: dict[str, Any] = Field(default_factory=dict)


class CostTypeDailyPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    dau: int = 0
    dev_cost_usd: float = 0.0
    infra_cost_usd: float = 0.0
    other_cost_usd: float = 0.0


class OpenRouterUsagePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    model: str
    requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    cache_hit_rate: float = 0.0


class OpenRouterCallPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    created_at: str
    model: str | None = None
    operation: str | None = None
    stage: str | None = None
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float = 0.0
    duration_ms: float | None = None
    success: bool = True
    error_message: str | None = None
    poster_id: str | None = None
    run_id: str | None = None


class GcpCostPreviewPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    gcp_service: str
    sku: str
    project_id: str
    cost_usd: float = 0.0
    credits_usd: float = 0.0
    currency: str = "USD"


class AcquisitionDailyPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    sessions: int = 0
    active_users: int = 0
    new_users: int = 0
    engaged_sessions: int = 0
    avg_session_duration: float = 0.0


class AcquisitionChannelPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    source: str
    medium: str
    campaign: str
    sessions: int = 0
    active_users: int = 0
    new_users: int = 0
    engaged_sessions: int = 0
    avg_session_duration: float = 0.0


class AcquisitionGeoDevicePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    country: str
    region: str
    device_category: str
    sessions: int = 0
    active_users: int = 0


class OverviewResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mau: int
    churned_users: int
    retention_d7: float = Field(..., description="D7 retention ratio 0-1")
    dau_series: list[DailyEngagementPoint]


class EngagementResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    series: list[DailyEngagementPoint]
    wau_series: list[WeeklyActivePoint]
    mau: int
    session_series: list[SessionRollupPoint] = Field(default_factory=list)
    engagement_by_weekday: list[EngagementWeekdayPoint] = Field(default_factory=list)
    engagement_by_hour: list[EngagementHourPoint] = Field(default_factory=list)


class AnalyticsSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    window_days: int
    latest_day: str | None = None
    dau: int = 0
    wau: int = 0
    mau: int = 0
    churned_users: int = 0
    retention_d7: float = Field(0.0, description="D7 retention ratio 0-1")
    top_queries: list[dict] = Field(default_factory=list)
    top_posters: list[dict] = Field(default_factory=list)


class AnalyticsSyncResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["idle", "running", "success", "failed"]
    started_at: dt.datetime | None = None
    finished_at: dt.datetime | None = None
    last_success_at: dt.datetime | None = None
    requested_by: str | None = None
    error_message: str | None = None
    rollup_result: dict | None = None
    parquet_result: dict | None = None
    rollup_result_decode_status: str = "missing"
    rollup_result_decode_error: str | None = None
    parquet_result_decode_status: str = "missing"
    parquet_result_decode_error: str | None = None


class FunnelResponse(BaseModel):
    search_view_like: dict[str, int]
    upload: dict[str, int]


class SearchQualityResponse(BaseModel):
    quality_daily: list[SearchQualityPoint]
    satisfaction_daily: list[SearchSatisfactionPoint]
    top_queries: list[dict]


class ContentResponse(BaseModel):
    day: str | None = None
    daily: list[ContentDailyPoint] = Field(default_factory=list)
    top_posters: list[ContentTopPosterPoint] = Field(default_factory=list)


class RetentionResponse(BaseModel):
    cohorts: list[dict]


class ChurnResponse(BaseModel):
    churned_users: int
    window_days: int


class ChurnBreakdownResponse(BaseModel):
    day: str | None
    window_days: int
    breakdown: list[ChurnBreakdownPoint]


class ReliabilityResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    series: list[SentryProjectStatPoint]
    top_issues: list[SentryIssuePoint]
    latest_day: str | None = None
    latest_day_status: str = "available"
    latest_day_reason: str | None = None
    latest_errors: int = 0
    latest_transactions: int = 0


class CostsResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    series: list[CostDailyPoint]
    series_by_type: list[CostTypeDailyPoint] = Field(default_factory=list)
    breakdown: list[CostBreakdownPoint]
    openrouter_usage: list[OpenRouterUsagePoint]
    openrouter_calls: list[OpenRouterCallPoint] = Field(default_factory=list)
    gcp_export_preview: list[GcpCostPreviewPoint] = Field(default_factory=list)
    latest_day: str | None = None
    latest_day_status: str = "available"
    latest_day_reason: str | None = None


class AcquisitionResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    series: list[AcquisitionDailyPoint]
    top_channels: list[AcquisitionChannelPoint]
    geo_device: list[AcquisitionGeoDevicePoint]
    latest_day: str | None = None
    latest_day_status: str = "available"
    latest_day_reason: str | None = None


class DatabaseSizeInfo(BaseModel):
    size_bytes: int = 0
    wal_size_bytes: int | None = None
    disk_usage_bytes: int | None = None
    table_count: int = 0


class DatabaseLimitInfo(BaseModel):
    plan: str
    database_limit_bytes: int | None = None
    storage_limit_bytes: int | None = None
    source: str = "default"


class DatabaseCategoryStat(BaseModel):
    name: str
    table_count: int = 0
    size_bytes: int = 0
    row_estimate: int = 0


class DatabaseTableStat(BaseModel):
    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    schema_name: str = Field(alias="schema")
    table: str
    size_bytes: int = 0
    table_bytes: int = 0
    index_bytes: int = 0
    row_estimate: int = 0


class StorageBucketStat(BaseModel):
    bucket_id: str
    object_count: int = 0
    size_bytes: int = 0


class DatabaseSectionStatus(BaseModel):
    status: Literal["ok", "permission_denied", "failed"]
    error_reason: str | None = None


class DatabaseSummaryResponse(BaseModel):
    generated_at: dt.datetime
    database: DatabaseSizeInfo
    limits: DatabaseLimitInfo
    categories: list[DatabaseCategoryStat] = Field(default_factory=list)
    largest_tables: list[DatabaseTableStat] = Field(default_factory=list)
    empty_tables: list[DatabaseTableStat] = Field(default_factory=list)
    storage_buckets: list[StorageBucketStat] = Field(default_factory=list)
    section_status: dict[str, DatabaseSectionStatus] = Field(default_factory=dict)


class ExternalIngestResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["success", "failed"]
    day: str | None = None
    started_at: dt.datetime | None = None
    finished_at: dt.datetime | None = None
    result: dict[str, Any] | None = None
    error_message: str | None = None


class MetricRunRequest(BaseModel):
    metric_id: str
    params: dict[str, Any] = Field(default_factory=dict)


class MetricRunResponse(BaseModel):
    metric_id: str
    data: Any
    meta: dict[str, Any] | None = None


# Sentry Issue Trace models
class StacktraceFrameModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    filename: str
    function: str
    lineno: int | None = None
    colno: int | None = None
    context_line: str | None = None
    pre_context: list[str] = Field(default_factory=list)
    post_context: list[str] = Field(default_factory=list)
    in_app: bool = True


class ExceptionValueModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str
    value: str
    frames: list[StacktraceFrameModel] = Field(default_factory=list)


class SentryIssueTraceResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    issue_id: str
    event_id: str
    title: str
    message: str | None = None
    platform: str | None = None
    timestamp: str | None = None
    exceptions: list[ExceptionValueModel] = Field(default_factory=list)
    tags: dict[str, str] = Field(default_factory=dict)
    contexts: dict[str, Any] = Field(default_factory=dict)


# Poster Inspector models


class PosterListItem(BaseModel):
    """Summary item for poster list view."""

    model_config = ConfigDict(extra="ignore")

    poster_id: str
    user_email: str | None = None
    status: str | None = None
    vision_status: str | None = None
    created_at: dt.datetime | None = None
    image_url: str | None = None


class PosterListResponse(BaseModel):
    """Paginated list of posters."""

    model_config = ConfigDict(extra="ignore")

    items: list[PosterListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class PosterUserInputs(BaseModel):
    """User-provided inputs from poster draft."""

    model_config = ConfigDict(extra="ignore")

    user_email: str | None = None
    uploaded_at: dt.datetime | None = None
    draft_status: str | None = None
    location_hint: str | None = None
    extra_context: str | None = None
    urls: list[str] = Field(default_factory=list)
    ticket_url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None


class PosterContextDocument(BaseModel):
    """Vision analysis and context document data."""

    model_config = ConfigDict(extra="ignore")

    vision_model: str | None = None
    is_safe: bool | None = None
    rejection_reason: str | None = None
    overall_theme: str | None = None
    visual_style: str | None = None
    target_audience: str | None = None
    atmosphere: str | None = None
    event_type: str | None = None
    notable_clues: list[str] = Field(default_factory=list)
    atmosphere_tags: list[str] = Field(default_factory=list)
    audience_tags: list[str] = Field(default_factory=list)
    poster_text: str | None = None
    text_hash: str | None = None
    context_document_text: str | None = None
    vision_result_raw: dict[str, Any] | None = None
    extracted_events: list[dict[str, Any]] = Field(default_factory=list)
    extracted_entities: list[dict[str, Any]] = Field(default_factory=list)
    field_sources: dict[str, str] = Field(default_factory=dict)
    json_shape_status: dict[str, str] = Field(default_factory=dict)
    json_shape_errors: dict[str, str] = Field(default_factory=dict)


class PosterCompiledOutput(BaseModel):
    """Compiled pulse script and enrichment data."""

    model_config = ConfigDict(extra="ignore")

    compiled_at: dt.datetime | None = None
    compiled_pulse_script: str | None = None
    search_blob: dict[str, Any] | None = None
    enrichment_providers: list[str] = Field(default_factory=list)
    venue_data: dict[str, Any] | None = None
    cost_summary: dict[str, Any] | None = None
    extracted_text: str | None = None
    word_count: int | None = None
    ocr_confidence: float | None = None
    json_shape_status: dict[str, str] = Field(default_factory=dict)
    json_shape_errors: dict[str, str] = Field(default_factory=dict)


class PosterDetailResponse(BaseModel):
    """Full poster detail with all processing data."""

    model_config = ConfigDict(extra="ignore")

    poster_id: str
    created_at: dt.datetime | None = None
    status: str | None = None
    vision_status: str | None = None
    image_url: str | None = None

    user_inputs: PosterUserInputs | None = None
    context_document: PosterContextDocument | None = None
    compiled_output: PosterCompiledOutput | None = None
