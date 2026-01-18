"""Analytics query service (Supabase-first)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import asyncpg

from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader


class AnalyticsQueryService(AnalyticsReader):
    """Queries telemetry rollups and raw events for admin analytics."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_daily_engagement(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT day, active_users, searches, views, likes, total_searches, zero_result_searches
            FROM telemetry_rollup_daily
            WHERE day >= $1 AND day < $2
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_mau(self, start: dt.datetime, end: dt.datetime) -> int:
        query = """
            SELECT COUNT(DISTINCT anon_id) AS mau
            FROM search_telemetry
            WHERE created_at >= $1 AND created_at < $2
              AND event_name IN ('search_submitted', 'event_viewed')
              AND anon_id IS NOT NULL
        """
        async with self._pool.acquire() as conn:
            value = await conn.fetchval(query, start, end)
        return int(value or 0)

    async def fetch_wau_series(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            WITH days AS (
                SELECT generate_series($1::date, $2::date - INTERVAL '1 day', INTERVAL '1 day')::date AS day
            ),
            activity AS (
                SELECT anon_id, date_trunc('day', created_at)::date AS day
                FROM search_telemetry
                WHERE created_at >= ($1::date - INTERVAL '6 day')
                  AND created_at < $2::date
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
                GROUP BY anon_id, day
            )
            SELECT
                days.day,
                COUNT(DISTINCT activity.anon_id) AS wau
            FROM days
            LEFT JOIN activity
              ON activity.day BETWEEN (days.day - INTERVAL '6 day')::date AND days.day
            GROUP BY days.day
            ORDER BY days.day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_churn(
        self,
        prev_start: dt.datetime,
        prev_end: dt.datetime,
        curr_start: dt.datetime,
        curr_end: dt.datetime,
    ) -> int:
        query = """
            WITH prev AS (
                SELECT DISTINCT anon_id
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
            ),
            curr AS (
                SELECT DISTINCT anon_id
                FROM search_telemetry
                WHERE created_at >= $3 AND created_at < $4
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
            )
            SELECT COUNT(*) AS churned
            FROM prev
            LEFT JOIN curr USING (anon_id)
            WHERE curr.anon_id IS NULL
        """
        async with self._pool.acquire() as conn:
            value = await conn.fetchval(query, prev_start, prev_end, curr_start, curr_end)
        return int(value or 0)

    async def fetch_funnel_search_view_like(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[str, int]:
        query = """
            WITH per_user AS (
                SELECT
                    anon_id,
                    MIN(created_at) FILTER (WHERE event_name = 'search_submitted') AS t_search,
                    MIN(created_at) FILTER (WHERE event_name = 'event_viewed') AS t_view,
                    MIN(created_at) FILTER (WHERE event_name = 'event_liked') AS t_like
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND anon_id IS NOT NULL
                GROUP BY anon_id
            )
            SELECT
                COUNT(*) FILTER (WHERE t_search IS NOT NULL) AS searched,
                COUNT(*) FILTER (WHERE t_view IS NOT NULL AND t_view >= t_search) AS viewed,
                COUNT(*) FILTER (
                    WHERE t_like IS NOT NULL
                      AND t_view IS NOT NULL
                      AND t_search IS NOT NULL
                      AND t_view >= t_search
                      AND t_like >= t_view
                ) AS liked
            FROM per_user
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, start, end)
        return {
            "searched": int(row["searched"] or 0),
            "viewed": int(row["viewed"] or 0),
            "liked": int(row["liked"] or 0),
        }

    async def fetch_funnel_upload(self, start: dt.datetime, end: dt.datetime) -> dict[str, int]:
        query = """
            WITH per_user AS (
                SELECT
                    anon_id,
                    MIN(created_at) FILTER (WHERE event_name = 'upload_started') AS t_started,
                    MIN(created_at) FILTER (WHERE event_name = 'upload_completed') AS t_completed
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND anon_id IS NOT NULL
                GROUP BY anon_id
            )
            SELECT
                COUNT(*) FILTER (WHERE t_started IS NOT NULL) AS started,
                COUNT(*) FILTER (WHERE t_completed IS NOT NULL AND t_completed >= t_started) AS completed
            FROM per_user
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, start, end)
        return {
            "started": int(row["started"] or 0),
            "completed": int(row["completed"] or 0),
        }

    async def fetch_top_queries(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        query = """
            SELECT day, query, search_count, unique_searchers
            FROM telemetry_rollup_top_queries_daily
            WHERE day = $1
            ORDER BY search_count DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_top_posters(self, week_start: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        query = """
            SELECT week_start, poster_id, views, likes, unique_viewers
            FROM telemetry_rollup_top_posters_weekly
            WHERE week_start = $1
            ORDER BY views DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, week_start, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[dict[str, Any]]:
        activity_end = end + dt.timedelta(days=30)
        query = """
            WITH first_seen AS (
                SELECT anon_id, date_trunc('day', MIN(created_at))::date AS cohort_day
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
                GROUP BY anon_id
            ),
            activity AS (
                SELECT anon_id, date_trunc('day', created_at)::date AS day
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $3
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
                GROUP BY anon_id, day
            )
            SELECT
                first_seen.cohort_day,
                COUNT(DISTINCT first_seen.anon_id) AS cohort_size,
                COUNT(DISTINCT CASE WHEN activity.day = first_seen.cohort_day + INTERVAL '1 day'
                    THEN activity.anon_id END) AS d1,
                COUNT(DISTINCT CASE WHEN activity.day = first_seen.cohort_day + INTERVAL '7 day'
                    THEN activity.anon_id END) AS d7,
                COUNT(DISTINCT CASE WHEN activity.day = first_seen.cohort_day + INTERVAL '30 day'
                    THEN activity.anon_id END) AS d30
            FROM first_seen
            LEFT JOIN activity USING (anon_id)
            GROUP BY first_seen.cohort_day
            ORDER BY first_seen.cohort_day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start, end, activity_end)
        return [_row_to_dict(row) for row in rows]


def _row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, (dt.date, dt.datetime)):
            result[key] = value.isoformat()
        else:
            result[key] = value
    return result
