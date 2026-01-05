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
        location,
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
        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb, $13,
        $14, $15, $16, $17, $18, $19, $20::jsonb
    )
"""

LEGACY_TELEMETRY_QUERY = """
    INSERT INTO search_telemetry (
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
        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11
    )
"""


class SearchTelemetryRepository:
    """Database operations for search telemetry."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool
        self._supports_extended_schema: bool | None = None

    async def insert_telemetry(
        self,
        payload: dict[str, Any],
    ) -> None:
        # asyncpg requires JSON string for jsonb cast, not a dict
        location = payload.get("location")
        location_json = json.dumps(location) if location else None
        event_properties = payload.get("event_properties")
        event_properties_json = json.dumps(event_properties) if event_properties else None

        async with self._pool.acquire() as conn:
            if self._supports_extended_schema is False:
                await conn.execute(
                    LEGACY_TELEMETRY_QUERY,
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
                return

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
                    location_json,
                    payload.get("ip_region"),
                    payload.get("referrer"),
                    payload.get("utm_source"),
                    payload.get("utm_medium"),
                    payload.get("utm_campaign"),
                    payload.get("utm_term"),
                    payload.get("utm_content"),
                    event_properties_json,
                )
                self._supports_extended_schema = True
            except asyncpg.UndefinedColumnError:
                # Telemetry should not block product flows; fallback to legacy schema if needed.
                logger.warning(
                    "search_telemetry schema missing extended columns; falling back to legacy insert",
                    exc_info=True,
                )
                self._supports_extended_schema = False
                await conn.execute(
                    LEGACY_TELEMETRY_QUERY,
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

    async def delete_by_anon_id(self, anon_id: str) -> None:
        """Delete telemetry rows by anonymous id."""
        query = "DELETE FROM search_telemetry WHERE anon_id = $1"
        async with self._pool.acquire() as conn:
            await conn.execute(query, anon_id)
