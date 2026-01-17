"""Fetch telemetry data for parquet export."""

from __future__ import annotations

import datetime as dt
from typing import Any

import asyncpg


class TelemetryExportRepository:
    """Queries telemetry tables for export to parquet."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_daily_rollups(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                active_users,
                searches,
                views,
                likes,
                uploads_completed,
                auth_completed,
                zero_result_searches,
                total_searches,
                updated_at
            FROM telemetry_rollup_daily
            WHERE day >= $1 AND day < $2
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start, end)
        return [_row_to_dict(row) for row in rows]

    async def fetch_top_queries(self, day: dt.date) -> list[dict[str, Any]]:
        query = """
            SELECT day, query, search_count, unique_searchers, created_at
            FROM telemetry_rollup_top_queries_daily
            WHERE day = $1
            ORDER BY search_count DESC
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day)
        return [_row_to_dict(row) for row in rows]

    async def fetch_top_posters_weekly(self, week_start: dt.date) -> list[dict[str, Any]]:
        query = """
            SELECT week_start, poster_id, views, likes, unique_viewers, created_at
            FROM telemetry_rollup_top_posters_weekly
            WHERE week_start = $1
            ORDER BY views DESC
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, week_start)
        return [_row_to_dict(row) for row in rows]

    async def fetch_raw_events(self, day: dt.date) -> list[dict[str, Any]]:
        start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(days=1)
        query = """
            SELECT
                created_at,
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
            FROM search_telemetry
            WHERE created_at >= $1 AND created_at < $2
            ORDER BY created_at
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start, end)
        return [_row_to_dict(row) for row in rows]


def _row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    return {key: row.get(key) for key in row}
