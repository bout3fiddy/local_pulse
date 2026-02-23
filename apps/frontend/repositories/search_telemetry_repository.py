"""Repository for search telemetry persistence."""

from __future__ import annotations

import json
import logging
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

EXTENDED_TELEMETRY_QUERY = """
    INSERT INTO search_telemetry (
        event_name,
        route,
        anon_id,
        query,
        results_count,
        status,
        error_message,
        timezone,
        device_type,
        browser,
        language,
        ip_region,
        referrer,
        utm_source,
        utm_medium,
        utm_campaign,
        utm_term,
        utm_content,
        event_properties
    )
    VALUES (
        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
        $14, $15, $16, $17, $18, $19::jsonb
    )
"""


class SearchTelemetryRepository:
    """Database operations for search telemetry."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert_telemetry(
        self,
        payload: dict[str, Any],
    ) -> None:
        # asyncpg requires JSON string for jsonb cast, not a dict
        event_properties = payload.get("event_properties")
        event_properties_json = json.dumps(event_properties) if event_properties else None

        async with self._pool.acquire() as conn:
            try:
                await conn.execute(
                    EXTENDED_TELEMETRY_QUERY,
                    payload.get("event_name"),
                    payload.get("route"),
                    payload.get("anon_id"),
                    payload.get("query"),
                    payload.get("results_count"),
                    payload.get("status"),
                    payload.get("error_message"),
                    payload.get("timezone"),
                    payload.get("device_type"),
                    payload.get("browser"),
                    payload.get("language"),
                    payload.get("ip_region"),
                    payload.get("referrer"),
                    payload.get("utm_source"),
                    payload.get("utm_medium"),
                    payload.get("utm_campaign"),
                    payload.get("utm_term"),
                    payload.get("utm_content"),
                    event_properties_json,
                )
            except asyncpg.UndefinedColumnError as exc:
                logger.error(
                    "search_telemetry extended schema is required; run pending migrations before writing telemetry",
                    exc_info=True,
                )
                raise RuntimeError(
                    "search_telemetry extended schema unavailable; migration required"
                ) from exc

    async def delete_by_anon_id(self, anon_id: str) -> None:
        """Delete telemetry rows by anonymous id."""
        query = "DELETE FROM search_telemetry WHERE anon_id = $1"
        async with self._pool.acquire() as conn:
            await conn.execute(query, anon_id)
