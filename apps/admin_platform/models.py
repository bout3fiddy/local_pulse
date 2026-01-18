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


class ContentDailyPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    poster_id: str
    views: int = 0
    likes: int = 0
    view_to_like_rate: float = 0.0
    unique_viewers: int = 0


class ChurnBreakdownPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    day: str
    churn_window_days: int
    last_event_name: str
    last_route: str
    count_users: int = 0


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
    top_posters: list[dict] = Field(default_factory=list)


class RetentionResponse(BaseModel):
    cohorts: list[dict]


class ChurnResponse(BaseModel):
    churned_users: int
    window_days: int


class ChurnBreakdownResponse(BaseModel):
    day: str | None
    window_days: int
    breakdown: list[ChurnBreakdownPoint]


class MetricRunRequest(BaseModel):
    metric_id: str
    params: dict[str, Any] = Field(default_factory=dict)


class MetricRunResponse(BaseModel):
    metric_id: str
    data: Any
    meta: dict[str, Any] | None = None
