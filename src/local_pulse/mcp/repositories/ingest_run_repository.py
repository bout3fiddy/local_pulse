"""Repository for mcp_ingest_runs persistence operations.

Concentrates all raw SQL for ingest run lifecycle in one module.
"""

import json
import logging
from typing import Any, TypedDict
from uuid import UUID, uuid4

import asyncpg

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.services._handler_helpers import _normalize_json_field, _require_pool

logger = logging.getLogger(__name__)

INGEST_RUN_RETURN_COLUMNS = """
    id, draft_id, owner_email, status, poster_id, event_url, error_message, blockers,
    idempotency_key, created_at, updated_at
"""
MCP_INGEST_RUNS_MIGRATION_ID = "20260219183000_add_mcp_ingest_runs.sql"

RUN_STATUS_QUEUED = "queued"
RUN_STATUS_PROCESSING = "processing"
RUN_STATUS_COMPILED = "compiled"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_DUPLICATE = "duplicate"
RUN_STATUS_REJECTED = "rejected"
TERMINAL_RUN_STATUSES = {
    RUN_STATUS_COMPILED,
    RUN_STATUS_FAILED,
    RUN_STATUS_DUPLICATE,
    RUN_STATUS_REJECTED,
}


class IngestRunUpdateFields(TypedDict, total=False):
    status: str
    poster_id: str
    event_url: str
    error_message: str
    blockers: list[str]


# ---------------------------------------------------------------------------
# Schema error mapping
# ---------------------------------------------------------------------------


def _ingest_schema_missing_error() -> MCPError:
    return MCPError(
        code=-32603,
        message=(
            "MCP ingest persistence is not initialized (missing table mcp_ingest_runs). "
            "Deploy queue-worker so startup migrations can run. "
            f"Expected migration: {MCP_INGEST_RUNS_MIGRATION_ID}."
        ),
        http_status=500,
    )


def _ingest_schema_drift_error() -> MCPError:
    return MCPError(
        code=-32603,
        message=(
            "MCP ingest persistence schema mismatch detected (legacy mcp_ingest_runs shape). "
            "Deploy queue-worker so startup migrations can run. "
            f"Expected migration: {MCP_INGEST_RUNS_MIGRATION_ID}."
        ),
        http_status=500,
    )


def _map_ingest_schema_error(exc: Exception) -> MCPError | None:
    if isinstance(exc, asyncpg.UndefinedTableError):
        return _ingest_schema_missing_error()
    if isinstance(exc, asyncpg.UndefinedColumnError):
        return _ingest_schema_drift_error()
    if isinstance(exc, asyncpg.NotNullViolationError):
        message = str(exc).lower()
        if "user_id" in message:
            return MCPError(
                code=-32603,
                message=(
                    "MCP ingest persistence schema mismatch: mcp_ingest_runs.user_id is NOT NULL. "
                    "Deploy queue-worker so startup migrations can run. "
                    f"Expected migration: {MCP_INGEST_RUNS_MIGRATION_ID}."
                ),
                http_status=500,
            )
        return _ingest_schema_drift_error()
    return None


def _raise_mapped_ingest_schema_error(exc: Exception) -> None:
    mapped = _map_ingest_schema_error(exc)
    if mapped is not None:
        raise mapped from exc


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def serialize_ingest_run_row(row: dict[str, Any]) -> dict[str, Any]:
    """Serialize a raw ingest run DB row into a JSON-friendly dict."""
    payload = dict(row)
    payload["run_id"] = str(payload.pop("id"))
    payload["draft_id"] = str(payload.get("draft_id")) if payload.get("draft_id") else None
    payload["poster_id"] = str(payload.get("poster_id")) if payload.get("poster_id") else None
    blockers = _normalize_json_field(payload.get("blockers"))
    payload["blockers"] = blockers if isinstance(blockers, list) else []
    payload["terminal"] = payload.get("status") in TERMINAL_RUN_STATUSES
    if payload.get("created_at"):
        payload["created_at"] = payload["created_at"].isoformat()
    if payload.get("updated_at"):
        payload["updated_at"] = payload["updated_at"].isoformat()
    return payload


# ---------------------------------------------------------------------------
# IngestRunStore (DAO)
# ---------------------------------------------------------------------------


class IngestRunStore:
    """DAO for mcp_ingest_runs persistence operations."""

    def __init__(self, *, pool: Any) -> None:
        self._pool = pool

    async def fetch_for_owner(self, *, run_id: UUID, owner_email: str) -> dict[str, Any] | None:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"""
                    SELECT {INGEST_RUN_RETURN_COLUMNS}
                    FROM mcp_ingest_runs
                    WHERE id = $1
                      AND owner_email = $2
                    LIMIT 1
                    """,
                    run_id,
                    owner_email,
                )
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        return dict(row) if row else None

    async def fetch_by_idempotency(
        self,
        *,
        draft_id: UUID,
        owner_email: str,
        idempotency_key: str,
    ) -> dict[str, Any] | None:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"""
                    SELECT {INGEST_RUN_RETURN_COLUMNS}
                    FROM mcp_ingest_runs
                    WHERE draft_id = $1
                      AND owner_email = $2
                      AND idempotency_key = $3
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    draft_id,
                    owner_email,
                    idempotency_key,
                )
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        return dict(row) if row else None

    async def create(
        self,
        *,
        draft_id: UUID,
        owner_email: str,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"""
                    INSERT INTO mcp_ingest_runs (
                        id,
                        draft_id,
                        owner_email,
                        status,
                        blockers,
                        idempotency_key,
                        created_at,
                        updated_at
                    )
                    VALUES ($1, $2, $3, $4, '[]'::jsonb, $5, NOW(), NOW())
                    RETURNING {INGEST_RUN_RETURN_COLUMNS}
                    """,
                    uuid4(),
                    draft_id,
                    owner_email,
                    RUN_STATUS_QUEUED,
                    idempotency_key,
                )
        except asyncpg.UniqueViolationError as exc:
            if idempotency_key:
                existing = await self.fetch_by_idempotency(
                    draft_id=draft_id,
                    owner_email=owner_email,
                    idempotency_key=idempotency_key,
                )
                if existing is not None:
                    return existing
            raise MCPError(
                code=-32603, message="Failed to create ingest run", http_status=500
            ) from exc
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        if not row:
            raise MCPError(code=-32603, message="Failed to create ingest run", http_status=500)
        return dict(row)

    async def update(
        self,
        *,
        run_id: UUID,
        owner_email: str,
        updates: IngestRunUpdateFields,
        conn: Any | None = None,
    ) -> dict[str, Any] | None:
        update_payload: dict[str, Any] = dict(updates)
        blockers = update_payload.get("blockers")
        if isinstance(blockers, list):
            update_payload["blockers"] = json.dumps(blockers)

        if not update_payload:
            return await self._fetch_with_optional_conn(
                run_id=run_id,
                owner_email=owner_email,
                conn=conn,
            )

        column_types = {"blockers": "::jsonb"}
        values: list[Any] = []
        set_parts: list[str] = []
        index = 1
        for column, value in update_payload.items():
            cast = column_types.get(column, "")
            set_parts.append(f"{column} = ${index}{cast}")
            values.append(value)
            index += 1
        set_parts.append("updated_at = NOW()")

        query = f"""
            UPDATE mcp_ingest_runs
            SET {", ".join(set_parts)}
            WHERE id = ${index}
              AND owner_email = ${index + 1}
            RETURNING {INGEST_RUN_RETURN_COLUMNS}
            """

        if conn is not None:
            row = await conn.fetchrow(
                query,
                *values,
                run_id,
                owner_email,
            )
            return dict(row) if row else None

        try:
            async with self._pool.acquire() as owned_conn:
                row = await owned_conn.fetchrow(
                    query,
                    *values,
                    run_id,
                    owner_email,
                )
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        return dict(row) if row else None

    async def _fetch_with_optional_conn(
        self,
        *,
        run_id: UUID,
        owner_email: str,
        conn: Any | None,
    ) -> dict[str, Any] | None:
        if conn is not None:
            row = await conn.fetchrow(
                f"""
                SELECT {INGEST_RUN_RETURN_COLUMNS}
                FROM mcp_ingest_runs
                WHERE id = $1
                  AND owner_email = $2
                LIMIT 1
                """,
                run_id,
                owner_email,
            )
            return dict(row) if row else None
        return await self.fetch_for_owner(run_id=run_id, owner_email=owner_email)


# ---------------------------------------------------------------------------
# Module-level convenience functions (preserve call-site compatibility)
# ---------------------------------------------------------------------------


def _ingest_run_store() -> IngestRunStore:
    return IngestRunStore(pool=_require_pool())


async def fetch_ingest_run_for_owner(*, run_id: UUID, owner_email: str) -> dict[str, Any] | None:
    return await _ingest_run_store().fetch_for_owner(
        run_id=run_id,
        owner_email=owner_email,
    )


async def fetch_ingest_run_by_idempotency(
    *,
    draft_id: UUID,
    owner_email: str,
    idempotency_key: str,
) -> dict[str, Any] | None:
    return await _ingest_run_store().fetch_by_idempotency(
        draft_id=draft_id,
        owner_email=owner_email,
        idempotency_key=idempotency_key,
    )


async def create_ingest_run(
    *,
    draft_id: UUID,
    owner_email: str,
    idempotency_key: str | None,
) -> dict[str, Any]:
    return await _ingest_run_store().create(
        draft_id=draft_id,
        owner_email=owner_email,
        idempotency_key=idempotency_key,
    )


async def update_ingest_run(
    *,
    run_id: UUID,
    owner_email: str,
    status: str | None = None,
    poster_id: str | None = None,
    event_url: str | None = None,
    error_message: str | None = None,
    blockers: list[str] | None = None,
    conn: Any | None = None,
) -> dict[str, Any] | None:
    updates: IngestRunUpdateFields = {}
    if status is not None:
        updates["status"] = status
    if poster_id is not None:
        updates["poster_id"] = poster_id
    if event_url is not None:
        updates["event_url"] = event_url
    if error_message is not None:
        updates["error_message"] = error_message
    if blockers is not None:
        updates["blockers"] = blockers

    return await _ingest_run_store().update(
        run_id=run_id,
        owner_email=owner_email,
        updates=updates,
        conn=conn,
    )
