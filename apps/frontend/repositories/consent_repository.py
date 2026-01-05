"""Repository for consent record persistence."""

from __future__ import annotations

from typing import Any

import asyncpg

INSERT_CONSENT_RECORD_QUERY = """
    INSERT INTO consent_records (
        token_hash,
        consent_version,
        essential,
        analytics_level,
        location_enabled,
        user_id,
        ip_region,
        user_agent
    )
    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
    RETURNING
        id,
        created_at,
        consent_version,
        essential,
        analytics_level,
        location_enabled
"""

FETCH_CONSENT_RECORD_QUERY = """
    SELECT
        id,
        created_at,
        consent_version,
        essential,
        analytics_level,
        location_enabled
    FROM consent_records
    WHERE token_hash = $1
    ORDER BY created_at DESC
    LIMIT 1
"""


class ConsentRepository:
    """Database operations for consent records."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert_consent_record(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                INSERT_CONSENT_RECORD_QUERY,
                payload.get("token_hash"),
                payload.get("consent_version"),
                payload.get("essential"),
                payload.get("analytics_level"),
                payload.get("location_enabled"),
                payload.get("user_id"),
                payload.get("ip_region"),
                payload.get("user_agent"),
            )
            if not row:
                raise RuntimeError("Failed to insert consent record")
            return dict(row)

    async def fetch_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(FETCH_CONSENT_RECORD_QUERY, token_hash)
            return dict(row) if row else None
