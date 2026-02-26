"""Tests for new metrics registry entries."""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock

import pytest

from local_pulse.admin_platform.analytics_platform.services.metrics_registry import run_metric


class _AnalyticsStub:
    def __init__(self) -> None:
        self.fetch_sentry_project_stats = AsyncMock(
            return_value=[{"day": "2026-01-18", "error_events_count": 5, "transaction_events_count": 7}]
        )
        self.fetch_sentry_top_issues = AsyncMock(return_value=[{"issue_id": "1"}])
        self.fetch_costs_daily = AsyncMock(return_value=[{"day": "2026-01-18", "cost_usd": 10}])
        self.fetch_costs_daily_by_vendor = AsyncMock(
            return_value=[
                {"day": "2026-01-18", "vendor": "openai", "cost_usd": 4},
                {"day": "2026-01-18", "vendor": "gcp", "cost_usd": 6},
            ]
        )
        self.fetch_daily_engagement = AsyncMock(
            return_value=[{"day": "2026-01-18", "active_users": 5}]
        )
        self.fetch_wau_series = AsyncMock(return_value=[])
        self.fetch_session_rollups = AsyncMock(return_value=[])
        self.fetch_engagement_by_weekday = AsyncMock(return_value=[])
        self.fetch_engagement_by_hour = AsyncMock(return_value=[])
        self.fetch_mau = AsyncMock(return_value=0)
        self.fetch_costs_breakdown = AsyncMock(return_value=[])
        self.fetch_openrouter_usage = AsyncMock(return_value=[])
        self.fetch_openrouter_calls = AsyncMock(return_value=[])
        self.fetch_gcp_costs_preview = AsyncMock(return_value=[])
        self.fetch_ga_acquisition_daily = AsyncMock(
            return_value=[
                {
                    "day": "2026-01-18",
                    "sessions": 100,
                    "active_users": 80,
                    "new_users": 40,
                    "engaged_sessions": 60,
                    "avg_session_duration": 120,
                }
            ]
        )
        self.fetch_ga_acquisition_channels = AsyncMock(return_value=[])
        self.fetch_ga_geo_device = AsyncMock(return_value=[])


@pytest.mark.asyncio
async def test_reliability_metric_runs_fetches() -> None:
    analytics = _AnalyticsStub()

    data = await run_metric("reliability", {"days": 7, "limit": 10}, analytics)

    analytics.fetch_sentry_project_stats.assert_awaited_once()
    analytics.fetch_sentry_top_issues.assert_awaited_once()
    assert data["latest_errors"] == 5


@pytest.mark.asyncio
async def test_costs_metric_builds_cost_per_dau() -> None:
    analytics = _AnalyticsStub()

    data = await run_metric("costs", {"days": 7, "limit": 10}, analytics)

    analytics.fetch_openrouter_calls.assert_awaited_once()
    assert data["series"][0]["cost_per_dau"] == 2
    assert data["series_by_type"][0]["dev_cost_usd"] == 4
    assert data["series_by_type"][0]["infra_cost_usd"] == 6


@pytest.mark.asyncio
async def test_costs_metric_handles_empty_series_with_preview_window() -> None:
    analytics = _AnalyticsStub()
    analytics.fetch_costs_daily = AsyncMock(return_value=[])
    analytics.fetch_costs_daily_by_vendor = AsyncMock(return_value=[])
    analytics.fetch_daily_engagement = AsyncMock(return_value=[])

    data = await run_metric(
        "costs",
        {"days": 7, "limit": 10, "openrouter_preview_days": 7, "gcp_preview_days": 7},
        analytics,
    )

    analytics.fetch_costs_breakdown.assert_not_called()
    analytics.fetch_openrouter_calls.assert_not_called()
    assert data["latest_day"] is None
    assert data["openrouter_calls"] == []


@pytest.mark.asyncio
async def test_acquisition_metric_returns_series() -> None:
    analytics = _AnalyticsStub()

    data = await run_metric("acquisition", {"days": 7, "limit": 10}, analytics)

    analytics.fetch_ga_acquisition_daily.assert_awaited_once()
    analytics.fetch_ga_acquisition_channels.assert_awaited_once()
    analytics.fetch_ga_geo_device.assert_awaited_once()
    assert data["series"][0]["sessions"] == 100


@pytest.mark.asyncio
async def test_costs_metric_accepts_native_date_latest_day() -> None:
    analytics = _AnalyticsStub()
    target_day = dt.date(2026, 1, 18)
    analytics.fetch_costs_daily = AsyncMock(return_value=[{"day": target_day, "cost_usd": 10}])
    analytics.fetch_costs_daily_by_vendor = AsyncMock(
        return_value=[{"day": target_day, "vendor": "openai", "cost_usd": 4}]
    )
    analytics.fetch_daily_engagement = AsyncMock(
        return_value=[{"day": target_day, "active_users": 5}]
    )

    data = await run_metric("costs", {"days": 7, "limit": 10}, analytics)

    assert data["latest_day"] == "2026-01-18"
    assert data["latest_day_status"] == "available"
    assert analytics.fetch_costs_breakdown.await_args.args[0] == target_day
