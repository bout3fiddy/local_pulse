"""Tests for analytics rollup repository and service."""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from apps.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    _parse_rowcount,
)
from apps.admin_platform.analytics_platform.services.rollup_service import (
    TelemetryRollupService,
)


def test_parse_rowcount_valid() -> None:
    assert _parse_rowcount("DELETE 12") == 12


def test_parse_rowcount_invalid() -> None:
    with pytest.raises(ValueError):
        _parse_rowcount("UNKNOWN")


@pytest.mark.asyncio
async def test_rollup_service_purges_rollups(monkeypatch: pytest.MonkeyPatch) -> None:
    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:  # type: ignore[override]
            return dt.datetime(2026, 1, 15, tzinfo=dt.timezone.utc)

    import apps.admin_platform.analytics_platform.services.rollup_service as rollup_module

    monkeypatch.setattr(rollup_module.dt, "datetime", FixedDateTime)

    repo = MagicMock()
    repo.upsert_daily_rollups = AsyncMock(return_value=1)
    repo.upsert_session_rollups = AsyncMock(return_value=8)
    repo.upsert_user_day = AsyncMock(return_value=9)
    repo.upsert_search_quality = AsyncMock(return_value=10)
    repo.upsert_search_satisfaction = AsyncMock(return_value=11)
    repo.upsert_content_daily = AsyncMock(return_value=12)
    repo.refresh_top_queries = AsyncMock(return_value=2)
    repo.refresh_churn_breakdown = AsyncMock(return_value=4)
    repo.refresh_top_posters_weekly = AsyncMock(return_value=3)
    repo.purge_raw_telemetry = AsyncMock(return_value=4)
    repo.purge_daily_rollups = AsyncMock(return_value=5)
    repo.purge_top_queries = AsyncMock(return_value=6)
    repo.purge_top_posters = AsyncMock(return_value=7)
    repo.purge_session_rollups = AsyncMock(return_value=8)
    repo.purge_churn_breakdown = AsyncMock(return_value=9)
    repo.purge_search_quality = AsyncMock(return_value=10)
    repo.purge_search_satisfaction = AsyncMock(return_value=11)
    repo.purge_content_daily = AsyncMock(return_value=12)
    repo.purge_user_day = AsyncMock(return_value=13)

    service = TelemetryRollupService(repo)
    result = await service.run_daily_rollups(days_back=1, top_queries_limit=10, top_posters_limit=5)

    expected_raw_before = dt.datetime(2025, 10, 17, tzinfo=dt.timezone.utc)
    expected_rollup_before = dt.date(2025, 1, 15)

    repo.purge_raw_telemetry.assert_awaited_once_with(expected_raw_before)
    repo.purge_daily_rollups.assert_awaited_once_with(expected_rollup_before)
    repo.purge_top_queries.assert_awaited_once_with(expected_rollup_before)
    repo.purge_top_posters.assert_awaited_once_with(expected_rollup_before)
    repo.purge_session_rollups.assert_awaited_once_with(expected_rollup_before)
    repo.purge_churn_breakdown.assert_awaited_once_with(expected_rollup_before)
    repo.purge_search_quality.assert_awaited_once_with(expected_rollup_before)
    repo.purge_search_satisfaction.assert_awaited_once_with(expected_rollup_before)
    repo.purge_content_daily.assert_awaited_once_with(expected_rollup_before)

    expected_day = dt.date(2026, 1, 14)
    repo.refresh_churn_breakdown.assert_has_awaits(
        [call(expected_day, 7), call(expected_day, 14)]
    )

    assert result.rollup_purged_rows == 68
    assert result.user_day_purged_rows == 13
