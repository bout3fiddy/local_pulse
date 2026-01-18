"""Telemetry rollup repository for admin analytics."""

from __future__ import annotations

import datetime as dt
import logging

import asyncpg


class TelemetryRollupRepository:
    """Database operations for telemetry rollups."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def upsert_daily_rollups(self, start: dt.datetime, end: dt.datetime) -> int:
        query = """
            INSERT INTO telemetry_rollup_daily (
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
            )
            SELECT
                date_trunc('day', created_at)::date AS day,
                COUNT(DISTINCT anon_id) FILTER (
                    WHERE event_name IN ('search_submitted', 'event_viewed')
                ) AS active_users,
                COUNT(*) FILTER (WHERE event_name = 'search_submitted') AS searches,
                COUNT(*) FILTER (WHERE event_name = 'event_viewed') AS views,
                COUNT(*) FILTER (WHERE event_name = 'event_liked') AS likes,
                COUNT(*) FILTER (WHERE event_name = 'upload_completed') AS uploads_completed,
                COUNT(*) FILTER (WHERE event_name = 'auth_completed') AS auth_completed,
                COUNT(*) FILTER (
                    WHERE event_name = 'search_submitted' AND results_count = 0
                ) AS zero_result_searches,
                COUNT(*) FILTER (WHERE event_name = 'search_submitted') AS total_searches,
                now() AS updated_at
            FROM search_telemetry
            WHERE created_at >= $1 AND created_at < $2
            GROUP BY 1
            ON CONFLICT (day) DO UPDATE
            SET
                active_users = EXCLUDED.active_users,
                searches = EXCLUDED.searches,
                views = EXCLUDED.views,
                likes = EXCLUDED.likes,
                uploads_completed = EXCLUDED.uploads_completed,
                auth_completed = EXCLUDED.auth_completed,
                zero_result_searches = EXCLUDED.zero_result_searches,
                total_searches = EXCLUDED.total_searches,
                updated_at = EXCLUDED.updated_at
        """
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, start, end)
        return _parse_rowcount(status)

    async def refresh_top_queries(self, day: dt.date, limit: int = 500) -> int:
        start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(days=1)
        delete_query = "DELETE FROM telemetry_rollup_top_queries_daily WHERE day = $1"
        insert_query = """
            INSERT INTO telemetry_rollup_top_queries_daily (
                day,
                query,
                search_count,
                unique_searchers
            )
            SELECT
                $1 AS day,
                query,
                COUNT(*) AS search_count,
                COUNT(DISTINCT anon_id) AS unique_searchers
            FROM search_telemetry
            WHERE created_at >= $2 AND created_at < $3
              AND event_name = 'search_submitted'
              AND query IS NOT NULL
              AND query <> ''
            GROUP BY query
            ORDER BY search_count DESC
            LIMIT $4
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(delete_query, day)
            status = await conn.execute(insert_query, day, start, end, limit)
        return _parse_rowcount(status)

    async def refresh_top_posters_weekly(self, week_start: dt.date, limit: int = 200) -> int:
        start = dt.datetime.combine(week_start, dt.time.min, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(days=7)
        delete_query = "DELETE FROM telemetry_rollup_top_posters_weekly WHERE week_start = $1"
        insert_query = """
            INSERT INTO telemetry_rollup_top_posters_weekly (
                week_start,
                poster_id,
                views,
                likes,
                unique_viewers
            )
            SELECT
                $1 AS week_start,
                poster_id,
                views,
                likes,
                unique_viewers
            FROM (
                SELECT
                    (event_properties ->> 'poster_id') AS poster_id,
                    COUNT(*) FILTER (WHERE event_name = 'event_viewed') AS views,
                    COUNT(*) FILTER (WHERE event_name = 'event_liked') AS likes,
                    COUNT(DISTINCT anon_id) FILTER (WHERE event_name = 'event_viewed') AS unique_viewers
                FROM search_telemetry
                WHERE created_at >= $2 AND created_at < $3
                  AND event_properties ? 'poster_id'
                  AND event_name IN ('event_viewed', 'event_liked')
                GROUP BY poster_id
                ORDER BY views DESC
                LIMIT $4
            ) ranked
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(delete_query, week_start)
            status = await conn.execute(insert_query, week_start, start, end, limit)
        return _parse_rowcount(status)

    async def purge_raw_telemetry(self, before: dt.datetime) -> int:
        query = "DELETE FROM search_telemetry WHERE created_at < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_daily_rollups(self, before: dt.date) -> int:
        query = "DELETE FROM telemetry_rollup_daily WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_top_queries(self, before: dt.date) -> int:
        query = "DELETE FROM telemetry_rollup_top_queries_daily WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_top_posters(self, before: dt.date) -> int:
        query = "DELETE FROM telemetry_rollup_top_posters_weekly WHERE week_start < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)


def _parse_rowcount(status: str) -> int:
    """Parse asyncpg status string to row count."""
    parts = status.split()
    if not parts:
        raise ValueError(f"Unexpected asyncpg status: {status!r}")
    try:
        return int(parts[-1])
    except ValueError as exc:
        logging.getLogger(__name__).warning("Unexpected asyncpg status: %s", status)
        raise ValueError(f"Unexpected asyncpg status: {status!r}") from exc
