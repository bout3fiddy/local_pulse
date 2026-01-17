"""Pydantic models for admin analytics API."""

from __future__ import annotations

import datetime as dt
from typing import Literal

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


class FunnelResponse(BaseModel):
    search_view_like: dict[str, int]
    upload: dict[str, int]


class SearchQualityResponse(BaseModel):
    daily: list[DailyEngagementPoint]
    top_queries: list[dict]


class ContentResponse(BaseModel):
    top_posters: list[dict]


class RetentionResponse(BaseModel):
    cohorts: list[dict]


class ChurnResponse(BaseModel):
    churned_users: int
    window_days: int
