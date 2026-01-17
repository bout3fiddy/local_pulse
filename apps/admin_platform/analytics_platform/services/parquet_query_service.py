"""DuckDB-backed analytics queries over Parquet exports."""

from __future__ import annotations

import asyncio
import datetime as dt
from pathlib import Path
from typing import Any

import duckdb


class ParquetAnalyticsQueryService:
    """Query Parquet exports with DuckDB for admin analytics."""

    def __init__(self, parquet_root: Path) -> None:
        self._root = parquet_root
        self._raw_glob = str(self._root / "raw" / "day=*" / "events.parquet")
        self._daily_rollup_glob = str(self._root / "rollups" / "daily" / "day=*" / "rollup.parquet")
        self._top_queries_glob = str(
            self._root / "rollups" / "top_queries" / "day=*" / "queries.parquet"
        )
        self._top_posters_glob = str(
            self._root / "rollups" / "top_posters" / "week_start=*" / "posters.parquet"
        )

    def has_data(self) -> bool:
        if not self._root.exists():
            return False
        return any(self._root.rglob("*.parquet"))

    async def fetch_daily_engagement(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            SELECT day, active_users, searches, views, likes, total_searches, zero_result_searches
            FROM read_parquet(?, hive_partitioning=1)
            WHERE day >= ? AND day < ?
            ORDER BY day
        """
        return await self._query(query, (self._daily_rollup_glob, start_date, end_date))

    async def fetch_mau(self, start: dt.datetime, end: dt.datetime) -> int:
        query = """
            SELECT COUNT(DISTINCT anon_id) AS mau
            FROM read_parquet(?, hive_partitioning=1)
            WHERE created_at >= ? AND created_at < ?
              AND event_name IN ('search_submitted', 'event_viewed')
              AND anon_id IS NOT NULL
        """
        return await self._fetch_value(query, (self._raw_glob, start, end))

    async def fetch_wau_series(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[dict[str, Any]]:
        query = """
            WITH days AS (
                SELECT generate_series(?::DATE, (?::DATE - INTERVAL '1 day'), INTERVAL '1 day') AS day
            ),
            activity AS (
                SELECT DISTINCT anon_id, CAST(created_at AS DATE) AS day
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
            )
            SELECT days.day, COUNT(DISTINCT activity.anon_id) AS wau
            FROM days
            LEFT JOIN activity
              ON activity.day BETWEEN (days.day - INTERVAL '6 day') AND days.day
            GROUP BY days.day
            ORDER BY days.day
        """
        start_dt = dt.datetime.combine(start_date, dt.time.min, tzinfo=dt.timezone.utc)
        end_dt = dt.datetime.combine(end_date, dt.time.min, tzinfo=dt.timezone.utc)
        return await self._query(
            query,
            (start_date, end_date, self._raw_glob, start_dt, end_dt),
        )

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
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
            ),
            curr AS (
                SELECT DISTINCT anon_id
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
            )
            SELECT COUNT(*) AS churned
            FROM prev
            LEFT JOIN curr USING (anon_id)
            WHERE curr.anon_id IS NULL
        """
        return await self._fetch_value(
            query,
            (self._raw_glob, prev_start, prev_end, self._raw_glob, curr_start, curr_end),
        )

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
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
                  AND anon_id IS NOT NULL
                GROUP BY anon_id
            )
            SELECT
                COUNT(*) FILTER (WHERE t_search IS NOT NULL) AS searched,
                COUNT(*) FILTER (WHERE t_view IS NOT NULL AND t_view >= t_search) AS viewed,
                COUNT(*) FILTER (WHERE t_like IS NOT NULL AND t_like >= t_view) AS liked
            FROM per_user
        """
        rows = await self._query(query, (self._raw_glob, start, end))
        row = rows[0] if rows else {}
        return {
            "searched": int(row.get("searched") or 0),
            "viewed": int(row.get("viewed") or 0),
            "liked": int(row.get("liked") or 0),
        }

    async def fetch_funnel_upload(self, start: dt.datetime, end: dt.datetime) -> dict[str, int]:
        query = """
            WITH per_user AS (
                SELECT
                    anon_id,
                    MIN(created_at) FILTER (WHERE event_name = 'upload_started') AS t_started,
                    MIN(created_at) FILTER (WHERE event_name = 'upload_completed') AS t_completed
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
                  AND anon_id IS NOT NULL
                GROUP BY anon_id
            )
            SELECT
                COUNT(*) FILTER (WHERE t_started IS NOT NULL) AS started,
                COUNT(*) FILTER (WHERE t_completed IS NOT NULL AND t_completed >= t_started) AS completed
            FROM per_user
        """
        rows = await self._query(query, (self._raw_glob, start, end))
        row = rows[0] if rows else {}
        return {
            "started": int(row.get("started") or 0),
            "completed": int(row.get("completed") or 0),
        }

    async def fetch_top_queries(self, day: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        path = self._root / "rollups" / "top_queries" / f"day={day}" / "queries.parquet"
        if not path.exists():
            return []
        query = """
            SELECT day, query, search_count, unique_searchers
            FROM read_parquet(?)
            ORDER BY search_count DESC
            LIMIT ?
        """
        return await self._query(query, (str(path), limit))

    async def fetch_top_posters(self, week_start: dt.date, limit: int = 50) -> list[dict[str, Any]]:
        path = (
            self._root / "rollups" / "top_posters" / f"week_start={week_start}" / "posters.parquet"
        )
        if not path.exists():
            return []
        query = """
            SELECT week_start, poster_id, views, likes, unique_viewers
            FROM read_parquet(?)
            ORDER BY views DESC
            LIMIT ?
        """
        return await self._query(query, (str(path), limit))

    async def fetch_retention(self, start: dt.datetime, end: dt.datetime) -> list[dict[str, Any]]:
        query = """
            WITH first_seen AS (
                SELECT anon_id, date_trunc('day', MIN(created_at))::DATE AS cohort_day
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
                  AND event_name IN ('search_submitted', 'event_viewed')
                  AND anon_id IS NOT NULL
                GROUP BY anon_id
            ),
            activity AS (
                SELECT anon_id, date_trunc('day', created_at)::DATE AS day
                FROM read_parquet(?, hive_partitioning=1)
                WHERE created_at >= ? AND created_at < ?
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
        return await self._query(
            query,
            (self._raw_glob, start, end, self._raw_glob, start, end),
        )

    async def _fetch_value(self, query: str, params: tuple[Any, ...]) -> int:
        rows = await self._query(query, params)
        if not rows:
            return 0
        value = next(iter(rows[0].values()), 0)
        return int(value or 0)

    async def _query(self, query: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._query_sync, query, params)

    def _query_sync(self, query: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        conn = duckdb.connect(database=":memory:")
        try:
            cursor = conn.execute(query, params)
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [_row_to_dict(columns, row) for row in rows]


def _row_to_dict(columns: list[str], row: tuple[Any, ...]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in zip(columns, row, strict=False):
        if isinstance(value, (dt.date, dt.datetime)):
            result[key] = value.isoformat()
        else:
            result[key] = value
    return result
