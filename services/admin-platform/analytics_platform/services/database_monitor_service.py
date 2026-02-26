"""Database monitoring service for Supabase-backed admin analytics."""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

import asyncpg

from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

MB = 1024 * 1024
GB = 1024 * 1024 * 1024

DEFAULT_CACHE_TTL_SECONDS = 300
MAX_TABLE_STATS = 2000
MAX_LARGEST_TABLES = 10
MAX_EMPTY_TABLES = 25
MAX_BUCKETS = 200

PLAN_LIMITS = {
    "free": {"database_limit_bytes": 500 * MB, "storage_limit_bytes": 1 * GB},
    "pro": {"database_limit_bytes": 8 * GB, "storage_limit_bytes": 100 * GB},
    "team": {"database_limit_bytes": 8 * GB, "storage_limit_bytes": 100 * GB},
    "enterprise": {"database_limit_bytes": None, "storage_limit_bytes": None},
}

CORE_TABLES = {
    "posters",
    "events",
    "entities",
    "vision_analysis",
    "poster_drafts",
    "event_likes",
    "user_profiles",
    "consent_records",
    "api_call_metrics",
    "poster_costs",
    "entity_cache",
    "event_types_registry",
}

SYSTEM_SCHEMAS = {"pg_catalog", "information_schema", "pg_toast"}
SectionHealth = Literal["ok", "permission_denied", "failed"]
SectionReasonRule = tuple[type[Exception], str]
SectionRules = tuple[SectionReasonRule, ...]
SectionPermissionLogMessages = Mapping[type[Exception], str]
SectionValueT = TypeVar("SectionValueT")

SCHEMA_CATEGORY_MAP = {
    "auth": "Auth",
    "storage": "Storage",
    "realtime": "Realtime",
}

SUPABASE_SYSTEM_SCHEMAS = {"supabase_migrations", "extensions", "graphql_public"}

PUBLIC_PREFIX_CATEGORY_RULES: tuple[tuple[str, str], ...] = (
    ("telemetry_", "Analytics"),
    ("analytics_", "Analytics"),
    ("ops_", "Ops"),
    ("sentry_", "Ops"),
    ("finance_", "FinOps"),
    ("ga_", "Acquisition"),
)

WAL_PERMISSION_RULES: SectionRules = (
    (asyncpg.InsufficientPrivilegeError, "insufficient_privilege"),
    (asyncpg.UndefinedFunctionError, "wal_function_unavailable"),
)

STORAGE_PERMISSION_RULES: SectionRules = (
    (asyncpg.InsufficientPrivilegeError, "insufficient_privilege"),
    (asyncpg.InvalidSchemaNameError, "storage_schema_unavailable"),
    (asyncpg.UndefinedTableError, "storage_schema_unavailable"),
)

TABLE_STATS_QUERY = """
    SELECT
        n.nspname AS schema,
        c.relname AS table,
        pg_total_relation_size(c.oid) AS total_bytes,
        pg_table_size(c.oid) AS table_bytes,
        pg_indexes_size(c.oid) AS index_bytes,
        COALESCE(s.n_live_tup, c.reltuples::bigint, 0) AS row_estimate
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid
    WHERE c.relkind = 'r'
      AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
    ORDER BY n.nspname, c.relname
    LIMIT $1
"""

DB_SIZE_QUERY = "SELECT pg_database_size(current_database()) AS database_size_bytes"
WAL_SIZE_QUERY = "SELECT COALESCE(SUM(size), 0)::bigint AS wal_size_bytes FROM pg_ls_waldir()"

STORAGE_BUCKETS_QUERY = """
    SELECT
        bucket_id,
        COUNT(*) AS object_count,
        COALESCE(SUM(COALESCE((metadata->>'size')::bigint, 0)), 0)::bigint AS size_bytes
    FROM storage.objects
    GROUP BY bucket_id
    ORDER BY size_bytes DESC
    LIMIT $1
"""


@dataclass
class _CacheEntry:
    expires_at: dt.datetime
    payload: dict[str, Any]


class DatabaseMonitorService:
    """Collect database size and usage metadata for the admin dashboard."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
    ) -> None:
        self._pool = pool
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cache: _CacheEntry | None = None

    async def fetch_summary(self, *, force_refresh: bool = False) -> dict[str, Any]:
        now = _now_utc()
        if not force_refresh and self._cache and now < self._cache.expires_at:
            return self._cache.payload

        summary = await self._build_summary(now)
        self._cache = _CacheEntry(
            expires_at=now + dt.timedelta(seconds=self._cache_ttl_seconds),
            payload=summary,
        )
        return summary

    async def _build_summary(self, now: dt.datetime) -> dict[str, Any]:
        async with self._pool.acquire() as conn:
            database_size = await conn.fetchval(DB_SIZE_QUERY)
            wal_size, wal_section = await _fetch_wal_size(conn)
            table_stats = await _fetch_table_stats(conn)
            storage_buckets, storage_section = await _fetch_storage_buckets(conn)

        table_count = len(table_stats)
        categories = _build_categories(table_stats)
        largest_tables = sorted(table_stats, key=lambda row: row["size_bytes"], reverse=True)[
            :MAX_LARGEST_TABLES
        ]
        empty_tables = [
            row
            for row in sorted(table_stats, key=lambda row: row["size_bytes"], reverse=True)
            if row["row_estimate"] == 0
        ][:MAX_EMPTY_TABLES]

        limits = _resolve_limits()
        disk_usage = None
        if wal_size is not None:
            disk_usage = int(database_size or 0) + int(wal_size or 0)

        return {
            "generated_at": now,
            "database": {
                "size_bytes": int(database_size or 0),
                "wal_size_bytes": wal_size,
                "disk_usage_bytes": disk_usage,
                "table_count": table_count,
            },
            "limits": limits,
            "categories": categories,
            "largest_tables": largest_tables,
            "empty_tables": empty_tables,
            "storage_buckets": storage_buckets,
            "section_status": {
                "database_size": _section_status("ok"),
                "table_stats": _section_status("ok"),
                "wal_size": wal_section,
                "storage_buckets": storage_section,
            },
        }


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


async def _fetch_table_stats(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    rows = await conn.fetch(TABLE_STATS_QUERY, MAX_TABLE_STATS)
    stats: list[dict[str, Any]] = []
    for row in rows:
        stats.append(
            {
                "schema": row["schema"],
                "table": row["table"],
                "size_bytes": int(row["total_bytes"] or 0),
                "table_bytes": int(row["table_bytes"] or 0),
                "index_bytes": int(row["index_bytes"] or 0),
                "row_estimate": int(row["row_estimate"] or 0),
            }
        )
    return stats


async def _fetch_wal_size(
    conn: asyncpg.Connection,
) -> tuple[int | None, dict[str, str | None]]:
    async def _query() -> int:
        value = await conn.fetchval(WAL_SIZE_QUERY)
        return int(value or 0)

    return await _fetch_guarded_section(
        fetcher=_query,
        permission_rules=WAL_PERMISSION_RULES,
        permission_log_message="WAL size query not permitted in this environment.",
        permission_log_messages={
            asyncpg.UndefinedFunctionError: "WAL size query function unavailable.",
        },
        failure_log_message="WAL size query failed.",
        permission_status="permission_denied",
        failure_status="failed",
        failure_reason="wal_query_failed",
        fallback_factory=lambda: None,
    )


async def _fetch_storage_buckets(
    conn: asyncpg.Connection,
) -> tuple[list[dict[str, Any]], dict[str, str | None]]:
    async def _query() -> list[dict[str, Any]]:
        rows = await conn.fetch(STORAGE_BUCKETS_QUERY, MAX_BUCKETS)
        buckets: list[dict[str, Any]] = []
        for row in rows:
            buckets.append(
                {
                    "bucket_id": row["bucket_id"],
                    "object_count": int(row["object_count"] or 0),
                    "size_bytes": int(row["size_bytes"] or 0),
                }
            )
        return buckets

    return await _fetch_guarded_section(
        fetcher=_query,
        permission_rules=STORAGE_PERMISSION_RULES,
        permission_log_message="Storage buckets query failed; storage schema may be unavailable.",
        failure_log_message="Storage buckets query failed due to an unexpected error.",
        permission_status="permission_denied",
        failure_status="failed",
        failure_reason="storage_query_failed",
        fallback_factory=list,
    )


async def _fetch_guarded_section(
    *,
    fetcher: Callable[[], Awaitable[SectionValueT]],
    permission_rules: SectionRules,
    permission_log_message: str,
    permission_log_messages: SectionPermissionLogMessages | None = None,
    failure_log_message: str,
    permission_status: SectionHealth,
    failure_status: SectionHealth,
    failure_reason: str,
    fallback_factory: Callable[[], SectionValueT],
) -> tuple[SectionValueT, dict[str, str | None]]:
    try:
        value = await fetcher()
        return value, _section_status("ok")
    except Exception as exc:
        for exception_type, reason in permission_rules:
            if isinstance(exc, exception_type):
                message = (
                    permission_log_messages.get(exception_type, permission_log_message)
                    if permission_log_messages
                    else permission_log_message
                )
                logger.warning(message, exc_info=True)
                return fallback_factory(), _section_status(permission_status, reason)
        logger.warning(failure_log_message, exc_info=True)
        return fallback_factory(), _section_status(failure_status, failure_reason)


def _build_categories(table_stats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    categories: dict[str, dict[str, Any]] = {}
    for row in table_stats:
        schema = row["schema"]
        table = row["table"]
        category = _classify_table(schema, table)
        entry = categories.setdefault(
            category,
            {"name": category, "table_count": 0, "size_bytes": 0, "row_estimate": 0},
        )
        entry["table_count"] += 1
        entry["size_bytes"] += row["size_bytes"]
        entry["row_estimate"] += row["row_estimate"]

    return sorted(categories.values(), key=lambda item: item["size_bytes"], reverse=True)


def _classify_table(schema: str, table: str) -> str:
    if schema in SYSTEM_SCHEMAS:
        return "System"
    if schema in SCHEMA_CATEGORY_MAP:
        return SCHEMA_CATEGORY_MAP[schema]
    if schema in SUPABASE_SYSTEM_SCHEMAS:
        return "Supabase System"
    if schema != "public":
        return f"{schema.title()} Schema"

    return _classify_public_table(table)


def _classify_public_table(table: str) -> str:
    if table in CORE_TABLES:
        return "Core"
    if table == "search_telemetry":
        return "Analytics"
    for prefix, category in PUBLIC_PREFIX_CATEGORY_RULES:
        if table.startswith(prefix):
            return category
    return "Other"


def _resolve_limits() -> dict[str, Any]:
    plan = (settings.supabase_plan or "pro").lower()
    defaults = PLAN_LIMITS.get(plan, {"database_limit_bytes": None, "storage_limit_bytes": None})
    database_limit_bytes = defaults["database_limit_bytes"]
    storage_limit_bytes = defaults["storage_limit_bytes"]
    source = "default"

    if settings.supabase_database_limit_mb:
        database_limit_bytes = int(settings.supabase_database_limit_mb) * MB
        source = "config"
    if settings.supabase_storage_limit_gb:
        storage_limit_bytes = int(settings.supabase_storage_limit_gb) * GB
        source = "config"

    return {
        "plan": plan,
        "database_limit_bytes": database_limit_bytes,
        "storage_limit_bytes": storage_limit_bytes,
        "source": source,
    }


def _section_status(
    status: SectionHealth,
    error_reason: str | None = None,
) -> dict[str, str | None]:
    return {"status": status, "error_reason": error_reason}
