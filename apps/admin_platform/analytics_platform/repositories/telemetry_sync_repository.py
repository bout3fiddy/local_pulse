"""Telemetry sync state repository for admin analytics."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import asyncpg

# `telemetry_sync_state.parquet_result` is intentionally excluded from this
# repository state shape. The column remains in schema for backward
# compatibility with older admin telemetry writes and is not used by runtime.
_SYNC_STATE_RETURNING_FIELDS = """
    id,
    status,
    started_at,
    finished_at,
    last_success_at,
    requested_by,
    error_message,
    rollup_result,
    updated_at
"""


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
        return await self._upsert_state(
            insert_columns="status, started_at, requested_by",
            insert_values="'running', $1, $2",
            update_assignments="""
                status = 'running',
                started_at = $1,
                finished_at = NULL,
                error_message = NULL,
                requested_by = $2
            """,
            params=(started_at, requested_by),
            conn=conn,
        )

    async def mark_finished(
        self,
        status: str,
        finished_at: dt.datetime,
        *,
        error_message: str | None = None,
        rollup_result: dict[str, Any] | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> dict[str, Any]:
        rollup_payload = _serialize_json(rollup_result)
        return await self._upsert_state(
            insert_columns="""
                status,
                finished_at,
                last_success_at,
                error_message,
                rollup_result
            """,
            insert_values="""
                $1,
                $2::timestamptz,
                CASE
                    WHEN $1 = 'success' THEN $2::timestamptz
                    ELSE NULL::timestamptz
                END,
                $3,
                $4::jsonb
            """,
            update_assignments="""
                status = $1,
                finished_at = $2::timestamptz,
                last_success_at = CASE
                    WHEN $1 = 'success' THEN $2::timestamptz
                    ELSE telemetry_sync_state.last_success_at
                END,
                error_message = $3,
                rollup_result = $4::jsonb
            """,
            params=(status, finished_at, error_message, rollup_payload),
            conn=conn,
        )

    async def _upsert_state(
        self,
        *,
        insert_columns: str,
        insert_values: str,
        update_assignments: str,
        params: tuple[Any, ...],
        conn: asyncpg.Connection | None,
    ) -> dict[str, Any]:
        query = f"""
            INSERT INTO telemetry_sync_state (
                id,
                {insert_columns},
                updated_at
            )
            VALUES (
                1,
                {insert_values},
                now()
            )
            ON CONFLICT (id) DO UPDATE
            SET {update_assignments},
                updated_at = now()
            RETURNING
                {_SYNC_STATE_RETURNING_FIELDS}
        """
        row = await self._fetchrow(query, params, conn)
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
