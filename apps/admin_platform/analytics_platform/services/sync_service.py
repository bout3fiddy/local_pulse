"""Telemetry sync orchestration for admin analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from dataclasses import asdict, dataclass
from typing import Any, Literal

import asyncpg

from apps.admin_platform.analytics_platform.repositories.telemetry_export_repository import (
    TelemetryExportRepository,
)
from apps.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    TelemetryRollupRepository,
)
from apps.admin_platform.analytics_platform.repositories.telemetry_sync_repository import (
    TelemetrySyncRepository,
)
from apps.admin_platform.analytics_platform.services.parquet_exporter import (
    ParquetExporter,
    ParquetExportResult,
)
from apps.admin_platform.analytics_platform.services.rollup_service import (
    RollupResult,
    TelemetryRollupService,
)
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

SyncStatus = Literal["idle", "running", "success", "failed"]
LOCK_KEY = 945_311_271


@dataclass
class AnalyticsSyncState:
    status: SyncStatus
    started_at: dt.datetime | None = None
    finished_at: dt.datetime | None = None
    last_success_at: dt.datetime | None = None
    requested_by: str | None = None
    error_message: str | None = None
    rollup_result: dict[str, Any] | None = None
    parquet_result: dict[str, Any] | None = None
    updated_at: dt.datetime | None = None


class AnalyticsSyncService:
    """Runs rollups/parquet exports and tracks sync state."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool
        self._sync_repo = TelemetrySyncRepository(pool)
        self._rollup_repo = TelemetryRollupRepository(pool)
        self._export_repo = TelemetryExportRepository(pool)

    async def get_state(self) -> AnalyticsSyncState:
        state = await self._sync_repo.fetch_state()
        if not state:
            return AnalyticsSyncState(status="idle")
        return _state_from_row(state)

    async def trigger_sync(self, requested_by: str | None = None) -> AnalyticsSyncState:
        state = await self.get_state()
        if state.status == "running":
            return state

        conn = await self._pool.acquire()
        locked = False
        try:
            locked = await conn.fetchval("SELECT pg_try_advisory_lock($1)", LOCK_KEY)
            if not locked:
                await self._pool.release(conn)
                return await self.get_state()

            started_at = dt.datetime.now(dt.timezone.utc)
            running = await self._sync_repo.mark_running(started_at, requested_by, conn=conn)

            asyncio.create_task(self._run_sync(conn))
            return _state_from_row(running)
        except Exception:
            if locked:
                await self._release_lock(conn)
            await self._pool.release(conn)
            raise

    async def _run_sync(self, conn: asyncpg.Connection) -> None:
        try:
            rollup_service = TelemetryRollupService(self._rollup_repo)
            rollup_result = await rollup_service.run_daily_rollups(
                days_back=settings.analytics_rollup_days_back,
                top_queries_limit=settings.analytics_top_queries_limit,
                top_posters_limit=settings.analytics_top_posters_limit,
            )

            parquet_result: dict[str, Any] | None = None
            if settings.analytics_use_parquet:
                exporter = ParquetExporter(self._export_repo)
                parquet_result = await self._export_recent_days(exporter)

            finished_at = dt.datetime.now(dt.timezone.utc)
            await self._sync_repo.mark_finished(
                "success",
                finished_at,
                rollup_result=_rollup_result_payload(rollup_result),
                parquet_result=parquet_result,
                conn=conn,
            )
        except Exception as exc:  # noqa: BLE001 - log + surface status
            logger.exception("Analytics sync failed")
            finished_at = dt.datetime.now(dt.timezone.utc)
            try:
                await self._sync_repo.mark_finished(
                    "failed",
                    finished_at,
                    error_message=str(exc),
                    rollup_result=None,
                    parquet_result=None,
                    conn=conn,
                )
            except Exception:
                logger.exception("Failed to update analytics sync status")
        finally:
            await self._release_lock(conn)
            await self._pool.release(conn)

    async def _export_recent_days(self, exporter: ParquetExporter) -> dict[str, Any]:
        utc_now = dt.datetime.now(dt.timezone.utc)
        days = max(1, settings.analytics_sync_export_days)
        results: list[ParquetExportResult] = []
        for offset in range(days):
            day = (utc_now - dt.timedelta(days=offset + 1)).date()
            results.append(await exporter.export_day(day))
        return _parquet_results_payload(results)

    async def _release_lock(self, conn: asyncpg.Connection) -> None:
        try:
            await conn.execute("SELECT pg_advisory_unlock($1)", LOCK_KEY)
        except Exception:
            logger.exception("Failed to release analytics sync lock")


def _state_from_row(row: dict[str, Any]) -> AnalyticsSyncState:
    return AnalyticsSyncState(
        status=row.get("status", "idle"),
        started_at=row.get("started_at"),
        finished_at=row.get("finished_at"),
        last_success_at=row.get("last_success_at"),
        requested_by=row.get("requested_by"),
        error_message=row.get("error_message"),
        rollup_result=row.get("rollup_result"),
        parquet_result=row.get("parquet_result"),
        updated_at=row.get("updated_at"),
    )


def _rollup_result_payload(result: RollupResult) -> dict[str, Any]:
    return asdict(result)


def _parquet_results_payload(results: list[ParquetExportResult]) -> dict[str, Any]:
    payload = {
        "days": [],
        "raw_events_written": 0,
        "daily_rollups_written": 0,
        "top_queries_written": 0,
        "top_posters_written": 0,
    }
    for result in results:
        payload["days"].append(str(result.day))
        payload["raw_events_written"] += result.raw_events_written
        payload["daily_rollups_written"] += result.daily_rollups_written
        payload["top_queries_written"] += result.top_queries_written
        payload["top_posters_written"] += result.top_posters_written
    return payload
