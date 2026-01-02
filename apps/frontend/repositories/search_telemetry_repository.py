"""Repository for search telemetry persistence."""

from __future__ import annotations

import json
from typing import Any

import asyncpg


class SearchTelemetryRepository:
    """Database operations for search telemetry."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert_telemetry(
        self,
        payload: dict[str, Any],
    ) -> None:
        query = """
            INSERT INTO search_telemetry (
                user_id,
                anon_id,
                query,
                results_count,
                status,
                error_message,
                timezone,
                device_type,
                browser,
                language,
                location,
                ip_region
            )
            VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12
            )
        """
        # asyncpg requires JSON string for jsonb cast, not a dict
        location = payload.get("location")
        location_json = json.dumps(location) if location else None

        async with self._pool.acquire() as conn:
            await conn.execute(
                query,
                payload.get("user_id"),
                payload.get("anon_id"),
                payload.get("query"),
                payload.get("results_count"),
                payload.get("status"),
                payload.get("error_message"),
                payload.get("timezone"),
                payload.get("device_type"),
                payload.get("browser"),
                payload.get("language"),
                location_json,
                payload.get("ip_region"),
            )
