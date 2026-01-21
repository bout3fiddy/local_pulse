"""Tests for analytics sync service staleness handling."""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock, MagicMock

import pytest

import apps.admin_platform.analytics_platform.services.sync_service as sync_module
from apps.admin_platform.analytics_platform.services.rollup_service import RollupResult
from apps.admin_platform.analytics_platform.services.sync_service import AnalyticsSyncService


@pytest.mark.asyncio
async def test_get_state_marks_stale_running_as_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:  # type: ignore[override]
            return dt.datetime(2026, 1, 18, 12, 0, tzinfo=dt.timezone.utc)

    monkeypatch.setattr(sync_module.dt, "datetime", FixedDateTime)
    monkeypatch.setattr(sync_module.settings, "analytics_sync_stale_minutes", 10)

    pool = MagicMock()
    service = AnalyticsSyncService(pool)
    stale_started = dt.datetime(2026, 1, 18, 11, 0, tzinfo=dt.timezone.utc)
    service._sync_repo.fetch_state = AsyncMock(  # type: ignore[assignment]
        return_value={"status": "running", "started_at": stale_started}
    )
    service._sync_repo.mark_finished = AsyncMock(  # type: ignore[assignment]
        return_value={"status": "failed", "finished_at": FixedDateTime.now(dt.timezone.utc)}
    )

    state = await service.get_state()

    service._sync_repo.mark_finished.assert_awaited_once()
    assert state.status == "failed"


@pytest.mark.asyncio
async def test_trigger_sync_runs_inline_and_returns_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:  # type: ignore[override]
            return dt.datetime(2026, 1, 18, 12, 0, tzinfo=dt.timezone.utc)

    monkeypatch.setattr(sync_module.dt, "datetime", FixedDateTime)
    monkeypatch.setattr(sync_module.settings, "analytics_sync_stale_minutes", 10)

    rollup_result = RollupResult(
        daily_rows=1,
        top_queries_rows=2,
        top_posters_rows=3,
        session_rows=4,
        user_day_rows=5,
        churn_breakdown_rows=6,
        search_quality_rows=7,
        search_satisfaction_rows=8,
        content_rows=9,
        purged_rows=4,
        rollup_purged_rows=5,
        user_day_purged_rows=6,
    )
    monkeypatch.setattr(
        sync_module.TelemetryRollupService,
        "run_daily_rollups",
        AsyncMock(return_value=rollup_result),
    )

    pool = MagicMock()
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=True)
    pool.acquire = AsyncMock(return_value=conn)
    pool.release = AsyncMock()

    service = AnalyticsSyncService(pool)
    service._sync_repo.fetch_state = AsyncMock(  # type: ignore[assignment]
        return_value=None
    )
    service._sync_repo.mark_running = AsyncMock(  # type: ignore[assignment]
        return_value={"status": "running", "started_at": FixedDateTime.now(dt.timezone.utc)}
    )
    service._sync_repo.mark_finished = AsyncMock(  # type: ignore[assignment]
        return_value={"status": "success", "finished_at": FixedDateTime.now(dt.timezone.utc)}
    )

    state = await service.trigger_sync(requested_by="me@example.com")

    service._sync_repo.mark_running.assert_awaited_once()
    service._sync_repo.mark_finished.assert_awaited_once()
    assert state.status == "success"


@pytest.mark.asyncio
async def test_trigger_sync_releases_lock_once_on_mark_running_error() -> None:
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=True)
    pool.acquire = AsyncMock(return_value=conn)
    pool.release = AsyncMock()

    service = AnalyticsSyncService(pool)
    service._sync_repo.fetch_state = AsyncMock(  # type: ignore[assignment]
        return_value=None
    )
    service._sync_repo.mark_running = AsyncMock(  # type: ignore[assignment]
        side_effect=RuntimeError("boom")
    )
    service._release_lock = AsyncMock()  # type: ignore[assignment]

    with pytest.raises(RuntimeError, match="boom"):
        await service.trigger_sync()

    service._release_lock.assert_awaited_once_with(conn)
    pool.release.assert_awaited_once_with(conn)


@pytest.mark.asyncio
async def test_get_state_decodes_rollup_json_payloads() -> None:
    pool = MagicMock()
    service = AnalyticsSyncService(pool)
    service._sync_repo.fetch_state = AsyncMock(  # type: ignore[assignment]
        return_value={
            "status": "success",
            "rollup_result": '{"daily_rows": 2}',
            "parquet_result": None,
        }
    )

    state = await service.get_state()

    assert state.rollup_result == {"daily_rows": 2}


@pytest.mark.asyncio
async def test_trigger_sync_returns_running_when_fresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> dt.datetime:  # type: ignore[override]
            return dt.datetime(2026, 1, 18, 12, 0, tzinfo=dt.timezone.utc)

    monkeypatch.setattr(sync_module.dt, "datetime", FixedDateTime)
    monkeypatch.setattr(sync_module.settings, "analytics_sync_stale_minutes", 60)

    pool = MagicMock()
    pool.acquire = AsyncMock()
    pool.release = AsyncMock()

    service = AnalyticsSyncService(pool)
    started_at = dt.datetime(2026, 1, 18, 11, 55, tzinfo=dt.timezone.utc)
    service._sync_repo.fetch_state = AsyncMock(  # type: ignore[assignment]
        return_value={"status": "running", "started_at": started_at}
    )
    service._sync_repo.mark_running = AsyncMock()  # type: ignore[assignment]

    state = await service.trigger_sync(requested_by="me@example.com")

    pool.acquire.assert_not_awaited()
    service._sync_repo.mark_running.assert_not_awaited()  # type: ignore[attr-defined]
    assert state.status == "running"
