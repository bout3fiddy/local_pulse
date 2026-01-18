"""Telemetry rollup repository for admin analytics."""

from __future__ import annotations

import datetime as dt
import logging

import asyncpg

from apps.admin_platform.analytics_platform.utils.telemetry import (
    ENGAGED_EVENTS,
    USER_ACTIVITY_EVENTS,
)

logger = logging.getLogger(__name__)

SESSION_GAP_MINUTES = 30
SEARCH_VIEW_WINDOW_MINUTES = 10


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
                    WHERE event_name = ANY($3)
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
            status = await conn.execute(query, start, end, list(ENGAGED_EVENTS))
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

    async def upsert_session_rollups(self, start: dt.datetime, end: dt.datetime) -> int:
        query = f"""
            WITH ordered AS (
                SELECT
                    anon_id,
                    created_at,
                    event_name,
                    route,
                    LAG(created_at) OVER (
                        PARTITION BY anon_id ORDER BY created_at
                    ) AS prev_ts
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND anon_id IS NOT NULL
            ),
            marks AS (
                SELECT *,
                    CASE
                        WHEN prev_ts IS NULL THEN 1
                        WHEN created_at - prev_ts > INTERVAL '{SESSION_GAP_MINUTES} minutes' THEN 1
                        ELSE 0
                    END AS is_new_session
                FROM ordered
            ),
            sessionized AS (
                SELECT *,
                    SUM(is_new_session) OVER (
                        PARTITION BY anon_id ORDER BY created_at
                    ) AS session_index
                FROM marks
            ),
            sessions AS (
                SELECT
                    date_trunc('day', MIN(created_at))::date AS day,
                    anon_id,
                    session_index,
                    MIN(created_at) AS session_start,
                    MAX(created_at) AS session_end,
                    COUNT(*) AS actions,
                    COUNT(*) FILTER (WHERE event_name = 'search_submitted') AS searches,
                    COUNT(*) FILTER (WHERE event_name = 'event_viewed') AS views,
                    COUNT(*) FILTER (WHERE event_name = 'event_liked') AS likes
                FROM sessionized
                GROUP BY anon_id, session_index
            ),
            rollup AS (
                SELECT
                    day,
                    COUNT(*) AS sessions,
                    AVG(EXTRACT(EPOCH FROM (session_end - session_start))) AS avg_session_length_sec,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY EXTRACT(EPOCH FROM (session_end - session_start))
                    ) AS p50_session_length_sec,
                    AVG(actions) AS actions_per_session,
                    AVG(searches) AS searches_per_session,
                    AVG(views) AS views_per_session,
                    CASE
                        WHEN SUM(views) > 0 THEN SUM(likes)::float / SUM(views)
                        ELSE 0
                    END AS view_to_like_rate
                FROM sessions
                GROUP BY day
            )
            INSERT INTO analytics_session_rollup_daily (
                day,
                sessions,
                avg_session_length_sec,
                p50_session_length_sec,
                actions_per_session,
                searches_per_session,
                views_per_session,
                view_to_like_rate,
                updated_at
            )
            SELECT
                day,
                sessions,
                COALESCE(avg_session_length_sec, 0),
                COALESCE(p50_session_length_sec, 0),
                COALESCE(actions_per_session, 0),
                COALESCE(searches_per_session, 0),
                COALESCE(views_per_session, 0),
                COALESCE(view_to_like_rate, 0),
                now() AS updated_at
            FROM rollup
            ON CONFLICT (day) DO UPDATE
            SET
                sessions = EXCLUDED.sessions,
                avg_session_length_sec = EXCLUDED.avg_session_length_sec,
                p50_session_length_sec = EXCLUDED.p50_session_length_sec,
                actions_per_session = EXCLUDED.actions_per_session,
                searches_per_session = EXCLUDED.searches_per_session,
                views_per_session = EXCLUDED.views_per_session,
                view_to_like_rate = EXCLUDED.view_to_like_rate,
                updated_at = EXCLUDED.updated_at
        """
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, start, end)
        return _parse_rowcount(status)

    async def upsert_user_day(self, start: dt.datetime, end: dt.datetime) -> int:
        query = """
            WITH first_seen AS (
                SELECT anon_id, date_trunc('day', MIN(created_at))::date AS first_seen_day
                FROM search_telemetry
                WHERE anon_id IS NOT NULL
                GROUP BY anon_id
            ),
            per_day AS (
                SELECT
                    date_trunc('day', created_at)::date AS day,
                    anon_id,
                    COUNT(*) FILTER (WHERE event_name = 'search_submitted') AS searches,
                    COUNT(*) FILTER (WHERE event_name = 'event_viewed') AS views,
                    COUNT(*) FILTER (WHERE event_name = 'event_liked') AS likes,
                    COUNT(*) FILTER (
                        WHERE event_name = 'search_submitted' AND results_count = 0
                    ) AS zero_result_searches,
                    COUNT(*) FILTER (
                        WHERE event_name = 'search_submitted' AND status = 'error'
                    ) AS errors
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND anon_id IS NOT NULL
                GROUP BY day, anon_id
            )
            INSERT INTO analytics_user_day (
                day,
                anon_id,
                searches,
                views,
                likes,
                zero_result_searches,
                errors,
                first_seen_day,
                updated_at
            )
            SELECT
                per_day.day,
                per_day.anon_id,
                per_day.searches,
                per_day.views,
                per_day.likes,
                per_day.zero_result_searches,
                per_day.errors,
                first_seen.first_seen_day,
                now() AS updated_at
            FROM per_day
            JOIN first_seen USING (anon_id)
            ON CONFLICT (day, anon_id) DO UPDATE
            SET
                searches = EXCLUDED.searches,
                views = EXCLUDED.views,
                likes = EXCLUDED.likes,
                zero_result_searches = EXCLUDED.zero_result_searches,
                errors = EXCLUDED.errors,
                first_seen_day = EXCLUDED.first_seen_day,
                updated_at = EXCLUDED.updated_at
        """
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, start, end)
        return _parse_rowcount(status)

    async def refresh_churn_breakdown(self, day: dt.date, window_days: int) -> int:
        start_prev = dt.datetime.combine(
            day - dt.timedelta(days=window_days * 2),
            dt.time.min,
            tzinfo=dt.timezone.utc,
        )
        end_prev = dt.datetime.combine(
            day - dt.timedelta(days=window_days),
            dt.time.min,
            tzinfo=dt.timezone.utc,
        )
        start_curr = end_prev
        end_curr = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)

        delete_query = """
            DELETE FROM analytics_churn_breakdown_daily
            WHERE day = $1 AND churn_window_days = $2
        """
        insert_query = """
            INSERT INTO analytics_churn_breakdown_daily (
                day,
                churn_window_days,
                last_event_name,
                last_route,
                count_users,
                updated_at
            )
            WITH prev AS (
                SELECT DISTINCT anon_id
                FROM search_telemetry
                WHERE created_at >= $3 AND created_at < $4
                  AND event_name = ANY($7)
                  AND anon_id IS NOT NULL
            ),
            curr AS (
                SELECT DISTINCT anon_id
                FROM search_telemetry
                WHERE created_at >= $5 AND created_at < $6
                  AND event_name = ANY($7)
                  AND anon_id IS NOT NULL
            ),
            churned AS (
                SELECT prev.anon_id
                FROM prev
                LEFT JOIN curr USING (anon_id)
                WHERE curr.anon_id IS NULL
            ),
            last_event AS (
                SELECT DISTINCT ON (t.anon_id)
                    t.anon_id,
                    t.event_name AS last_event_name,
                    COALESCE(t.route, '') AS last_route
                FROM search_telemetry t
                JOIN churned ch ON ch.anon_id = t.anon_id
                WHERE t.created_at < $5
                ORDER BY t.anon_id, t.created_at DESC
            )
            SELECT
                $1::date AS day,
                $2::int AS churn_window_days,
                last_event_name,
                last_route,
                COUNT(*) AS count_users,
                now() AS updated_at
            FROM last_event
            GROUP BY last_event_name, last_route
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(delete_query, day, window_days)
            status = await conn.execute(
                insert_query,
                day,
                window_days,
                start_prev,
                end_prev,
                start_curr,
                end_curr,
                list(USER_ACTIVITY_EVENTS),
            )
        return _parse_rowcount(status)

    async def upsert_search_quality(self, start: dt.datetime, end: dt.datetime) -> int:
        query = f"""
            WITH searches AS (
                SELECT
                    anon_id,
                    query,
                    created_at,
                    date_trunc('day', created_at)::date AS day,
                    results_count,
                    status
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name = 'search_submitted'
                  AND anon_id IS NOT NULL
            ),
            views AS (
                SELECT anon_id, created_at
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name = 'event_viewed'
                  AND anon_id IS NOT NULL
            ),
            search_totals AS (
                SELECT
                    day,
                    COUNT(*) AS total_searches,
                    COUNT(*) FILTER (WHERE results_count = 0) AS zero_result_searches,
                    COUNT(*) FILTER (WHERE status = 'error') AS error_searches
                FROM searches
                GROUP BY day
            ),
            search_to_view AS (
                SELECT
                    s.day,
                    COUNT(*) FILTER (
                        WHERE EXISTS (
                            SELECT 1
                            FROM views v
                            WHERE v.anon_id = s.anon_id
                              AND v.created_at >= s.created_at
                              AND v.created_at <= s.created_at + INTERVAL '{SEARCH_VIEW_WINDOW_MINUTES} minutes'
                        )
                    ) AS searches_with_view
                FROM searches s
                GROUP BY s.day
            ),
            repeats AS (
                SELECT
                    day,
                    COUNT(*) FILTER (
                        WHERE prev_ts IS NOT NULL
                          AND created_at - prev_ts <= INTERVAL '{SEARCH_VIEW_WINDOW_MINUTES} minutes'
                    ) AS repeat_searches,
                    COUNT(*) AS total_searches
                FROM (
                    SELECT
                        date_trunc('day', created_at)::date AS day,
                        anon_id,
                        query,
                        created_at,
                        LAG(created_at) OVER (PARTITION BY anon_id, query ORDER BY created_at) AS prev_ts
                    FROM searches
                ) ordered
                GROUP BY day
            ),
            first_view AS (
                SELECT
                    s.day,
                    EXTRACT(EPOCH FROM (MIN(v.created_at) - s.created_at)) AS seconds
                FROM searches s
                JOIN views v
                  ON v.anon_id = s.anon_id
                 AND v.created_at >= s.created_at
                 AND v.created_at <= s.created_at + INTERVAL '{SEARCH_VIEW_WINDOW_MINUTES} minutes'
                GROUP BY s.day, s.anon_id, s.created_at
            ),
            p50 AS (
                SELECT
                    day,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY seconds) AS p50_seconds
                FROM first_view
                GROUP BY day
            ),
            days AS (
                SELECT generate_series(
                    $1::date,
                    ($2::date - INTERVAL '1 day')::date,
                    INTERVAL '1 day'
                )::date AS day
            )
            INSERT INTO analytics_search_quality_daily (
                day,
                total_searches,
                zero_result_rate,
                error_rate,
                search_to_view_conversion,
                search_repeats_rate,
                time_to_first_view_p50,
                updated_at
            )
            SELECT
                days.day,
                COALESCE(search_totals.total_searches, 0) AS total_searches,
                CASE
                    WHEN COALESCE(search_totals.total_searches, 0) > 0
                    THEN (COALESCE(search_totals.zero_result_searches, 0)::float
                        / search_totals.total_searches)
                    ELSE 0
                END AS zero_result_rate,
                CASE
                    WHEN COALESCE(search_totals.total_searches, 0) > 0
                    THEN (COALESCE(search_totals.error_searches, 0)::float
                        / search_totals.total_searches)
                    ELSE 0
                END AS error_rate,
                CASE
                    WHEN COALESCE(search_totals.total_searches, 0) > 0
                    THEN (COALESCE(search_to_view.searches_with_view, 0)::float
                        / search_totals.total_searches)
                    ELSE 0
                END AS search_to_view_conversion,
                CASE
                    WHEN COALESCE(repeats.total_searches, 0) > 0
                    THEN (COALESCE(repeats.repeat_searches, 0)::float
                        / repeats.total_searches)
                    ELSE 0
                END AS search_repeats_rate,
                COALESCE(p50.p50_seconds, 0) AS time_to_first_view_p50,
                now() AS updated_at
            FROM days
            LEFT JOIN search_totals ON search_totals.day = days.day
            LEFT JOIN search_to_view ON search_to_view.day = days.day
            LEFT JOIN repeats ON repeats.day = days.day
            LEFT JOIN p50 ON p50.day = days.day
            ON CONFLICT (day) DO UPDATE
            SET
                total_searches = EXCLUDED.total_searches,
                zero_result_rate = EXCLUDED.zero_result_rate,
                error_rate = EXCLUDED.error_rate,
                search_to_view_conversion = EXCLUDED.search_to_view_conversion,
                search_repeats_rate = EXCLUDED.search_repeats_rate,
                time_to_first_view_p50 = EXCLUDED.time_to_first_view_p50,
                updated_at = EXCLUDED.updated_at
        """
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, start, end)
        return _parse_rowcount(status)

    async def upsert_search_satisfaction(self, start: dt.datetime, end: dt.datetime) -> int:
        query = f"""
            WITH searches AS (
                SELECT
                    anon_id,
                    created_at,
                    date_trunc('day', created_at)::date AS day
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name = 'search_submitted'
                  AND anon_id IS NOT NULL
            ),
            views AS (
                SELECT anon_id, created_at
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name = 'event_viewed'
                  AND anon_id IS NOT NULL
            ),
            likes AS (
                SELECT anon_id, created_at
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                  AND event_name = 'event_liked'
                  AND anon_id IS NOT NULL
            ),
            scored AS (
                SELECT
                    s.day,
                    CASE
                        WHEN EXISTS (
                            SELECT 1 FROM views v
                            WHERE v.anon_id = s.anon_id
                              AND v.created_at >= s.created_at
                              AND v.created_at <= s.created_at + INTERVAL '{SEARCH_VIEW_WINDOW_MINUTES} minutes'
                        ) THEN 1 ELSE 0
                    END AS view_score,
                    CASE
                        WHEN EXISTS (
                            SELECT 1 FROM likes l
                            WHERE l.anon_id = s.anon_id
                              AND l.created_at >= s.created_at
                              AND l.created_at <= s.created_at + INTERVAL '{SEARCH_VIEW_WINDOW_MINUTES} minutes'
                        ) THEN 2 ELSE 0
                    END AS like_score
                FROM searches s
            ),
            agg AS (
                SELECT
                    day,
                    COUNT(*) AS searches_count,
                    COUNT(*) FILTER (WHERE view_score = 1) AS views_within_10m,
                    COUNT(*) FILTER (WHERE like_score = 2) AS likes_within_10m,
                    SUM(view_score + like_score) AS total_score
                FROM scored
                GROUP BY day
            ),
            days AS (
                SELECT generate_series(
                    $1::date,
                    ($2::date - INTERVAL '1 day')::date,
                    INTERVAL '1 day'
                )::date AS day
            )
            INSERT INTO analytics_search_satisfaction_daily (
                day,
                searches_count,
                views_within_10m,
                likes_within_10m,
                satisfaction_score,
                updated_at
            )
            SELECT
                days.day,
                COALESCE(agg.searches_count, 0),
                COALESCE(agg.views_within_10m, 0),
                COALESCE(agg.likes_within_10m, 0),
                CASE
                    WHEN COALESCE(agg.searches_count, 0) > 0
                    THEN COALESCE(agg.total_score, 0)::float / agg.searches_count
                    ELSE 0
                END AS satisfaction_score,
                now() AS updated_at
            FROM days
            LEFT JOIN agg ON agg.day = days.day
            ON CONFLICT (day) DO UPDATE
            SET
                searches_count = EXCLUDED.searches_count,
                views_within_10m = EXCLUDED.views_within_10m,
                likes_within_10m = EXCLUDED.likes_within_10m,
                satisfaction_score = EXCLUDED.satisfaction_score,
                updated_at = EXCLUDED.updated_at
        """
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, start, end)
        return _parse_rowcount(status)

    async def upsert_content_daily(self, start: dt.datetime, end: dt.datetime) -> int:
        query = """
            INSERT INTO analytics_content_daily (
                day,
                poster_id,
                views,
                likes,
                view_to_like_rate,
                unique_viewers,
                updated_at
            )
            SELECT
                date_trunc('day', created_at)::date AS day,
                event_properties ->> 'poster_id' AS poster_id,
                COUNT(*) FILTER (WHERE event_name = 'event_viewed') AS views,
                COUNT(*) FILTER (WHERE event_name = 'event_liked') AS likes,
                CASE
                    WHEN COUNT(*) FILTER (WHERE event_name = 'event_viewed') > 0
                    THEN COUNT(*) FILTER (WHERE event_name = 'event_liked')::float
                        / COUNT(*) FILTER (WHERE event_name = 'event_viewed')
                    ELSE 0
                END AS view_to_like_rate,
                COUNT(DISTINCT anon_id) FILTER (WHERE event_name = 'event_viewed') AS unique_viewers,
                now() AS updated_at
            FROM search_telemetry
            WHERE created_at >= $1 AND created_at < $2
              AND event_properties ? 'poster_id'
              AND event_name IN ('event_viewed', 'event_liked')
            GROUP BY 1, 2
            ON CONFLICT (day, poster_id) DO UPDATE
            SET
                views = EXCLUDED.views,
                likes = EXCLUDED.likes,
                view_to_like_rate = EXCLUDED.view_to_like_rate,
                unique_viewers = EXCLUDED.unique_viewers,
                updated_at = EXCLUDED.updated_at
        """
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, start, end)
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

    async def purge_session_rollups(self, before: dt.date) -> int:
        query = "DELETE FROM analytics_session_rollup_daily WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_user_day(self, before: dt.date) -> int:
        query = "DELETE FROM analytics_user_day WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_churn_breakdown(self, before: dt.date) -> int:
        query = "DELETE FROM analytics_churn_breakdown_daily WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_search_quality(self, before: dt.date) -> int:
        query = "DELETE FROM analytics_search_quality_daily WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_search_satisfaction(self, before: dt.date) -> int:
        query = "DELETE FROM analytics_search_satisfaction_daily WHERE day < $1"
        async with self._pool.acquire() as conn:
            status = await conn.execute(query, before)
        return _parse_rowcount(status)

    async def purge_content_daily(self, before: dt.date) -> int:
        query = "DELETE FROM analytics_content_daily WHERE day < $1"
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
        logger.warning("Unexpected asyncpg status: %s", status)
        raise ValueError(f"Unexpected asyncpg status: {status!r}") from exc
