"""Telemetry sync orchestration for admin analytics."""

from __future__ import annotations

import datetime as dt
import json
import logging
from dataclasses import asdict, dataclass
from typing import Any, Literal

import asyncpg

from apps.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    TelemetryRollupRepository,
)
from apps.admin_platform.analytics_platform.repositories.telemetry_sync_repository import (
    TelemetrySyncRepository,
)
from apps.admin_platform.analytics_platform.services.rollup_service import (
    RollupResult,
    TelemetryRollupService,
)
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

SyncStatus = Literal["idle", "running", "success", "failed"]
JsonDecodeStatus = Literal[
    "missing", "decoded", "malformed_json", "invalid_type", "non_object_json"
]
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
    rollup_result_decode_status: JsonDecodeStatus = "missing"
    rollup_result_decode_error: str | None = None
    parquet_result_decode_status: JsonDecodeStatus = "missing"
    parquet_result_decode_error: str | None = None
    updated_at: dt.datetime | None = None


class AnalyticsSyncService:
    """Runs rollups and tracks sync state."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool
        self._sync_repo = TelemetrySyncRepository(pool)
        self._rollup_repo = TelemetryRollupRepository(pool)

    async def get_state(self) -> AnalyticsSyncState:
        state = await self._sync_repo.fetch_state()
        if not state:
            return AnalyticsSyncState(status="idle")
        now = dt.datetime.now(dt.timezone.utc)
        sync_state = _state_from_row(state)
        if self._is_stale(sync_state, now):
            failed = await self._sync_repo.mark_finished(
                "failed",
                now,
                error_message="Sync marked stale and reset.",
                rollup_result=None,
                parquet_result=None,
            )
            return _state_from_row(failed)
        return sync_state

    async def trigger_sync(self, requested_by: str | None = None) -> AnalyticsSyncState:
        state = await self.get_state()
        now = dt.datetime.now(dt.timezone.utc)
        if state.status == "running":
            return state

        conn: asyncpg.Connection | None = None
        locked = False
        try:
            conn = await self._pool.acquire()
            locked = await conn.fetchval("SELECT pg_try_advisory_lock($1)", LOCK_KEY)
            if not locked:
                return await self.get_state()

            started_at = now
            await self._sync_repo.mark_running(started_at, requested_by, conn=conn)

            rollup_service = TelemetryRollupService(self._rollup_repo)
            parquet_result: dict[str, Any] | None = None
            try:
                rollup_result = await rollup_service.run_daily_rollups(
                    days_back=settings.analytics_rollup_days_back,
                    top_queries_limit=settings.analytics_top_queries_limit,
                    top_posters_limit=settings.analytics_top_posters_limit,
                )
                finished_at = dt.datetime.now(dt.timezone.utc)
                finished = await self._sync_repo.mark_finished(
                    "success",
                    finished_at,
                    rollup_result=_rollup_result_payload(rollup_result),
                    parquet_result=parquet_result,
                    conn=conn,
                )
                return _state_from_row(finished)
            except Exception as exc:  # noqa: BLE001 - log + surface status
                logger.exception("Analytics sync failed")
                finished_at = dt.datetime.now(dt.timezone.utc)
                failed = await self._sync_repo.mark_finished(
                    "failed",
                    finished_at,
                    error_message=str(exc),
                    rollup_result=None,
                    parquet_result=None,
                    conn=conn,
                )
                return _state_from_row(failed)
        finally:
            if conn is not None:
                if locked:
                    await self._release_lock(conn)
                await self._pool.release(conn)

    async def _release_lock(self, conn: asyncpg.Connection) -> None:
        try:
            await conn.execute("SELECT pg_advisory_unlock($1)", LOCK_KEY)
        except Exception:
            logger.exception("Failed to release analytics sync lock")

    def _is_stale(self, state: AnalyticsSyncState, now: dt.datetime) -> bool:
        if state.status != "running":
            return False
        if state.started_at is None:
            return True
        started_at = state.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=dt.timezone.utc)
        stale_after = dt.timedelta(minutes=settings.analytics_sync_stale_minutes)
        return (now - started_at) > stale_after


def _state_from_row(row: dict[str, Any]) -> AnalyticsSyncState:
    rollup_result = _decode_json(row.get("rollup_result"))
    parquet_result = _decode_json(row.get("parquet_result"))
    return AnalyticsSyncState(
        status=row.get("status", "idle"),
        started_at=row.get("started_at"),
        finished_at=row.get("finished_at"),
        last_success_at=row.get("last_success_at"),
        requested_by=row.get("requested_by"),
        error_message=row.get("error_message"),
        rollup_result=rollup_result.value,
        parquet_result=parquet_result.value,
        rollup_result_decode_status=rollup_result.status,
        rollup_result_decode_error=rollup_result.error,
        parquet_result_decode_status=parquet_result.status,
        parquet_result_decode_error=parquet_result.error,
        updated_at=row.get("updated_at"),
    )


def _rollup_result_payload(result: RollupResult) -> dict[str, Any]:
    return asdict(result)


@dataclass(frozen=True)
class _DecodedJson:
    value: dict[str, Any] | None
    status: JsonDecodeStatus
    error: str | None = None


def _decode_json(value: Any) -> _DecodedJson:
    if value is None or isinstance(value, dict):
        if value is None:
            return _DecodedJson(value=None, status="missing")
        return _DecodedJson(value=value, status="decoded")
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            return _DecodedJson(
                value=None,
                status="malformed_json",
                error=f"JSON decode failed: {exc.msg}",
            )
        if not isinstance(parsed, dict):
            return _DecodedJson(
                value=None,
                status="non_object_json",
                error=f"Expected object JSON but got {type(parsed).__name__}.",
            )
        return _DecodedJson(value=parsed, status="decoded")
    return _DecodedJson(
        value=None,
        status="invalid_type",
        error=f"Expected dict or JSON string but got {type(value).__name__}.",
    )
