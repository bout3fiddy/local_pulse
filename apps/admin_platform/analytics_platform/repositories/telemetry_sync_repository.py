"""Telemetry sync state repository for admin analytics."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import asyncpg


class TelemetrySyncRepository:
    """Database operations for telemetry sync state."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_state(self, conn: asyncpg.Connection | None = None) -> dict[str, Any] | None:
        query = """
            SELECT
                id,
                status,
                started_at,
                finished_at,
                last_success_at,
                requested_by,
                error_message,
                rollup_result,
                parquet_result,
                updated_at
            FROM telemetry_sync_state
            WHERE id = 1
        """
        row = await self._fetchrow(query, (), conn)
        if not row:
            return None
        return dict(row)

    async def mark_running(
        self,
        started_at: dt.datetime,
        requested_by: str | None,
        conn: asyncpg.Connection | None = None,
    ) -> dict[str, Any]:
        query = """
            INSERT INTO telemetry_sync_state (
                id,
                status,
                started_at,
                requested_by,
                updated_at
            )
            VALUES (1, 'running', $1, $2, now())
            ON CONFLICT (id) DO UPDATE
            SET status = 'running',
                started_at = $1,
                finished_at = NULL,
                error_message = NULL,
                requested_by = $2,
                updated_at = now()
            RETURNING
                id,
                status,
                started_at,
                finished_at,
                last_success_at,
                requested_by,
                error_message,
                rollup_result,
                parquet_result,
                updated_at
        """
        row = await self._fetchrow(query, (started_at, requested_by), conn)
        return dict(row)

    async def mark_finished(
        self,
        status: str,
        finished_at: dt.datetime,
        *,
        error_message: str | None = None,
        rollup_result: dict[str, Any] | None = None,
        parquet_result: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> dict[str, Any]:
        rollup_payload = _serialize_json(rollup_result)
        parquet_payload = _serialize_json(parquet_result)
        query = """
            INSERT INTO telemetry_sync_state (
                id,
                status,
                finished_at,
                last_success_at,
                error_message,
                rollup_result,
                parquet_result,
                updated_at
            )
            VALUES (
                1,
                $1,
                $2::timestamptz,
                CASE
                    WHEN $1 = 'success' THEN $2::timestamptz
                    ELSE NULL::timestamptz
                END,
                $3,
                $4::jsonb,
                $5::jsonb,
                now()
            )
            ON CONFLICT (id) DO UPDATE
            SET status = $1,
                finished_at = $2::timestamptz,
                last_success_at = CASE
                    WHEN $1 = 'success' THEN $2::timestamptz
                    ELSE telemetry_sync_state.last_success_at
                END,
                error_message = $3,
                rollup_result = $4::jsonb,
                parquet_result = $5::jsonb,
                updated_at = now()
            RETURNING
                id,
                status,
                started_at,
                finished_at,
                last_success_at,
                requested_by,
                error_message,
                rollup_result,
                parquet_result,
                updated_at
        """
        row = await self._fetchrow(
            query,
            (status, finished_at, error_message, rollup_payload, parquet_payload),
            conn,
        )
        if not row:
            raise RuntimeError("Failed to update telemetry sync state")
        return dict(row)

    async def _fetchrow(
        self,
        query: str,
        params: tuple[Any, ...],
        conn: asyncpg.Connection | None,
    ) -> asyncpg.Record | None:
        if conn is not None:
            return await conn.fetchrow(query, *params)
        async with self._pool.acquire() as pool_conn:
            return await pool_conn.fetchrow(query, *params)


def _serialize_json(payload: dict[str, Any] | None) -> str | None:
    if payload is None:
        return None
    return json.dumps(payload)
