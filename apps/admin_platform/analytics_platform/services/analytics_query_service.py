"""Analytics query service (Supabase-first)."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from typing import Any

import asyncpg

from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from apps.admin_platform.analytics_platform.utils.telemetry import (
    ENGAGED_EVENTS,
    USER_ACTIVITY_EVENTS,
)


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

    async def fetch_session_rollups(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                sessions,
                avg_session_length_sec,
                p50_session_length_sec,
                actions_per_session,
                searches_per_session,
                views_per_session,
                view_to_like_rate
            FROM analytics_session_rollup_daily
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
              AND event_name = ANY($3)
              AND anon_id IS NOT NULL
        """
        async with self._pool.acquire() as conn:
            value = await conn.fetchval(query, start, end, list(ENGAGED_EVENTS))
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
                  AND event_name = ANY($3)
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
            rows = await conn.fetch(query, start_date, end_date, list(ENGAGED_EVENTS))
        return [_row_to_dict(row) for row in rows]

    async def fetch_engagement_by_weekday(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[dict[str, Any]]:
        query = """
            WITH weekdays AS (
                SELECT generate_series(1, 7) AS weekday
            ),
            agg AS (
                SELECT
                    EXTRACT(ISODOW FROM created_at)::int AS weekday,
                    COUNT(*) FILTER (WHERE event_name = ANY($3)) AS engagements,
                    COUNT(DISTINCT anon_id) FILTER (
                        WHERE event_name = ANY($3) AND anon_id IS NOT NULL
                    ) AS active_users
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                GROUP BY 1
            )
            SELECT
                weekdays.weekday,
                COALESCE(agg.active_users, 0) AS active_users,
                COALESCE(agg.engagements, 0) AS engagements
            FROM weekdays
            LEFT JOIN agg ON agg.weekday = weekdays.weekday
            ORDER BY weekdays.weekday
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start, end, list(ENGAGED_EVENTS))
        return [_row_to_dict(row) for row in rows]

    async def fetch_engagement_by_hour(
        self, start: dt.datetime, end: dt.datetime
    ) -> list[dict[str, Any]]:
        query = """
            WITH hours AS (
                SELECT generate_series(0, 23) AS hour
            ),
            agg AS (
                SELECT
                    EXTRACT(HOUR FROM created_at)::int AS hour,
                    COUNT(*) FILTER (WHERE event_name = ANY($3)) AS engagements,
                    COUNT(DISTINCT anon_id) FILTER (
                        WHERE event_name = ANY($3) AND anon_id IS NOT NULL
                    ) AS active_users
                FROM search_telemetry
                WHERE created_at >= $1 AND created_at < $2
                GROUP BY 1
            )
            SELECT
                hours.hour,
                COALESCE(agg.active_users, 0) AS active_users,
                COALESCE(agg.engagements, 0) AS engagements
            FROM hours
            LEFT JOIN agg ON agg.hour = hours.hour
            ORDER BY hours.hour
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start, end, list(ENGAGED_EVENTS))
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
                  AND event_name = ANY($5)
                  AND anon_id IS NOT NULL
            ),
            curr AS (
                SELECT DISTINCT anon_id
                FROM search_telemetry
                WHERE created_at >= $3 AND created_at < $4
                  AND event_name = ANY($5)
                  AND anon_id IS NOT NULL
            )
            SELECT COUNT(*) AS churned
            FROM prev
            LEFT JOIN curr USING (anon_id)
            WHERE curr.anon_id IS NULL
        """
        async with self._pool.acquire() as conn:
            value = await conn.fetchval(
                query,
                prev_start,
                prev_end,
                curr_start,
                curr_end,
                list(USER_ACTIVITY_EVENTS),
            )
        return int(value or 0)

    async def fetch_churn_breakdown(
        self, day: dt.date, window_days: int, limit: int = 25
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                churn_window_days,
                last_event_name,
                last_route,
                count_users
            FROM analytics_churn_breakdown_daily
            WHERE day = $1 AND churn_window_days = $2
            ORDER BY count_users DESC
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, window_days, limit)
        return [_row_to_dict(row) for row in rows]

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
            SELECT
                weekly.week_start,
                weekly.poster_id,
                weekly.views,
                weekly.likes,
                weekly.unique_viewers,
                events.title,
                events.description,
                events.event_datetime,
                events.event_datetimes,
                events.location,
                events.event_page_url,
                events.is_cancelled,
                events.is_sold_out,
                events.is_postponed,
                posters.website_url,
                posters.user_provided_url,
                posters.ticketing_url,
                posters.poster_text,
                posters.status AS poster_status,
                posters.overall_theme,
                posters.visual_style,
                posters.atmosphere,
                posters.region
            FROM telemetry_rollup_top_posters_weekly AS weekly
            LEFT JOIN posters
              ON posters.poster_id::text = weekly.poster_id
            LEFT JOIN events
              ON events.poster_id = posters.poster_id
            WHERE weekly.week_start = $1
            ORDER BY weekly.views DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, week_start, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_content_daily(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        query = """
            SELECT
                daily.day,
                daily.poster_id,
                daily.views,
                daily.likes,
                daily.view_to_like_rate,
                daily.unique_viewers,
                events.title,
                events.description,
                events.event_datetime,
                events.event_datetimes,
                events.location,
                events.event_page_url,
                events.is_cancelled,
                events.is_sold_out,
                events.is_postponed,
                posters.website_url,
                posters.user_provided_url,
                posters.ticketing_url,
                posters.poster_text,
                posters.status AS poster_status,
                posters.overall_theme,
                posters.visual_style,
                posters.atmosphere,
                posters.region
            FROM analytics_content_daily AS daily
            LEFT JOIN posters
              ON posters.poster_id::text = daily.poster_id
            LEFT JOIN events
              ON events.poster_id = posters.poster_id
            WHERE daily.day = $1
            ORDER BY daily.views DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[dict[str, Any]]:
        start_date = start.date()
        end_date = end.date()
        activity_end = end_date + dt.timedelta(days=30)
        query = """
            WITH cohorts AS (
                SELECT anon_id, first_seen_day AS cohort_day
                FROM analytics_user_day
                WHERE first_seen_day IS NOT NULL
                  AND first_seen_day >= $1 AND first_seen_day < $2
                GROUP BY anon_id, first_seen_day
            ),
            activity AS (
                SELECT anon_id, day
                FROM analytics_user_day
                WHERE day >= $1 AND day < $3
            )
            SELECT
                cohorts.cohort_day,
                COUNT(DISTINCT cohorts.anon_id) AS cohort_size,
                COUNT(DISTINCT CASE WHEN activity.day = cohorts.cohort_day + 1
                    THEN activity.anon_id END) AS d1,
                COUNT(DISTINCT CASE WHEN activity.day = cohorts.cohort_day + 7
                    THEN activity.anon_id END) AS d7,
                COUNT(DISTINCT CASE WHEN activity.day = cohorts.cohort_day + 30
                    THEN activity.anon_id END) AS d30
            FROM cohorts
            LEFT JOIN activity USING (anon_id)
            GROUP BY cohorts.cohort_day
            ORDER BY cohorts.cohort_day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date, activity_end)
        return [_row_to_dict(row) for row in rows]

    async def fetch_search_quality_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                total_searches,
                zero_result_rate,
                error_rate,
                search_to_view_conversion,
                search_repeats_rate,
                time_to_first_view_p50
            FROM analytics_search_quality_daily
            WHERE day >= $1 AND day < $2
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_search_satisfaction_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                searches_count,
                views_within_10m,
                likes_within_10m,
                satisfaction_score
            FROM analytics_search_satisfaction_daily
            WHERE day >= $1 AND day < $2
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_sentry_project_stats(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                SUM(error_events_count) AS error_events_count,
                SUM(transaction_events_count) AS transaction_events_count
            FROM ops_sentry_project_stats_daily
            WHERE day >= $1 AND day < $2
            GROUP BY day
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_sentry_top_issues(self, day: dt.date, limit: int = 20) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                issue_id,
                project_slug,
                title,
                count,
                first_seen,
                last_seen,
                is_unresolved,
                permalink,
                short_id,
                level,
                culprit,
                platform,
                user_count,
                type
            FROM ops_sentry_top_issues_daily
            WHERE day = $1
            ORDER BY count DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_costs_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                SUM(cost_usd) AS cost_usd
            FROM finance_costs_daily
            WHERE day >= $1 AND day < $2
            GROUP BY day
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_costs_breakdown(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                vendor,
                service,
                cost_usd,
                currency,
                metadata
            FROM finance_costs_daily
            WHERE day = $1
            ORDER BY cost_usd DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_costs_daily_by_vendor(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                vendor,
                SUM(cost_usd) AS cost_usd
            FROM finance_costs_daily
            WHERE day >= $1 AND day < $2
            GROUP BY day, vendor
            ORDER BY day, vendor
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_openrouter_usage(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                model,
                requests,
                prompt_tokens,
                completion_tokens,
                total_tokens,
                cost_usd,
                cache_hit_rate
            FROM finance_openrouter_usage_daily
            WHERE day = $1
            ORDER BY cost_usd DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_openrouter_usage_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                model,
                requests,
                prompt_tokens,
                completion_tokens,
                total_tokens,
                cost_usd,
                cache_hit_rate
            FROM (
                SELECT
                    day,
                    model,
                    requests,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    cost_usd,
                    cache_hit_rate,
                    ROW_NUMBER() OVER (PARTITION BY day ORDER BY cost_usd DESC) AS rn
                FROM finance_openrouter_usage_daily
                WHERE day >= $1 AND day <= $2
            ) ranked
            WHERE rn <= $3
            ORDER BY day DESC, cost_usd DESC
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_openrouter_calls(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        start_dt = dt.datetime.combine(start_date, dt.time.min, tzinfo=dt.timezone.utc)
        end_dt = dt.datetime.combine(end_date, dt.time.min, tzinfo=dt.timezone.utc)
        query = """
            SELECT
                created_at,
                model,
                operation,
                stage,
                tokens_input,
                tokens_output,
                cost_usd,
                duration_ms,
                success,
                error_message,
                poster_id,
                run_id
            FROM api_call_metrics
            WHERE provider = 'openrouter'
              AND created_at >= $1
              AND created_at < $2
            ORDER BY created_at DESC
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_dt, end_dt, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_gcp_costs_preview(
        self,
        day: dt.date | None,
        limit: int = 50,
        *,
        allow_fallback_day: bool = False,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                gcp_service,
                sku,
                project_id,
                cost_usd,
                credits_usd
            FROM finance_gcp_costs_daily
            WHERE day = $1
            ORDER BY cost_usd DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            target_day = day
            if target_day is None:
                target_day = await conn.fetchval("SELECT MAX(day) FROM finance_gcp_costs_daily")
            if target_day is None:
                return []
            rows = await conn.fetch(query, target_day, limit)
            if not rows and day is not None and allow_fallback_day:
                fallback_day = await conn.fetchval("SELECT MAX(day) FROM finance_gcp_costs_daily")
                if fallback_day and fallback_day != target_day:
                    rows = await conn.fetch(query, fallback_day, limit)
        results = [_row_to_dict(row) for row in rows]
        for row in results:
            row.setdefault("currency", "USD")
        return results

    async def fetch_gcp_costs_preview_range(
        self, start_date: dt.date, end_date: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                gcp_service,
                sku,
                project_id,
                cost_usd,
                credits_usd
            FROM (
                SELECT
                    day,
                    gcp_service,
                    sku,
                    project_id,
                    cost_usd,
                    credits_usd,
                    ROW_NUMBER() OVER (PARTITION BY day ORDER BY cost_usd DESC) AS rn
                FROM finance_gcp_costs_daily
                WHERE day >= $1 AND day <= $2
            ) ranked
            WHERE rn <= $3
            ORDER BY day DESC, cost_usd DESC
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date, limit)
        results = [_row_to_dict(row) for row in rows]
        for row in results:
            row.setdefault("currency", "USD")
        return results

    async def fetch_ga_acquisition_daily(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                SUM(sessions) AS sessions,
                SUM(active_users) AS active_users,
                SUM(new_users) AS new_users,
                SUM(engaged_sessions) AS engaged_sessions,
                CASE
                    WHEN SUM(sessions) > 0 THEN
                        SUM(avg_session_duration * sessions) / SUM(sessions)
                    ELSE 0
                END AS avg_session_duration
            FROM ga_daily_acquisition
            WHERE day >= $1 AND day < $2
            GROUP BY day
            ORDER BY day
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, start_date, end_date)
        return [_row_to_dict(row) for row in rows]

    async def fetch_ga_acquisition_channels(
        self, day: dt.date, limit: int = 50
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                source,
                medium,
                campaign,
                sessions,
                active_users,
                new_users,
                engaged_sessions,
                avg_session_duration
            FROM ga_daily_acquisition
            WHERE day = $1
            ORDER BY sessions DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]

    async def fetch_ga_geo_device(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        query = """
            SELECT
                day,
                country,
                region,
                device_category,
                sessions,
                active_users
            FROM ga_daily_geo_device
            WHERE day = $1
            ORDER BY sessions DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, day, limit)
        return [_row_to_dict(row) for row in rows]


def _row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, (dt.date, dt.datetime)):
            result[key] = value.isoformat()
        elif isinstance(value, uuid.UUID):
            result[key] = str(value)
        elif isinstance(value, Decimal):
            result[key] = float(value)
        elif key in {"metadata", "labels"} and isinstance(value, str):
            try:
                result[key] = json.loads(value)
            except json.JSONDecodeError:
                result[key] = value
        else:
            result[key] = value
    return result
