"""Database operations for FinOps cost rollups."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import Any

import asyncpg


@dataclass(frozen=True)
class FinanceCostRow:
    day: dt.date
    vendor: str
    service: str
    cost_usd: float
    currency: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class GcpCostRow:
    day: dt.date
    gcp_service: str
    sku: str
    project_id: str
    cost_usd: float
    credits_usd: float
    labels: dict[str, Any]


@dataclass(frozen=True)
class OpenRouterUsageRow:
    day: dt.date
    model: str
    requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    cache_hit_rate: float


class FinOpsRepository:
    """Persistence for FinOps rollups."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def upsert_finance_costs(self, rows: list[FinanceCostRow]) -> int:
        if not rows:
            return 0
        query = """
            INSERT INTO finance_costs_daily (
                day,
                vendor,
                service,
                cost_usd,
                currency,
                metadata,
                updated_at
            )
            VALUES ($1, $2, $3, $4, $5, $6::jsonb, now())
            ON CONFLICT (day, vendor, service) DO UPDATE
            SET
                cost_usd = EXCLUDED.cost_usd,
                currency = EXCLUDED.currency,
                metadata = EXCLUDED.metadata,
                updated_at = EXCLUDED.updated_at
        """
        values = [
            (
                row.day,
                row.vendor,
                row.service,
                float(row.cost_usd),
                row.currency,
                json.dumps(row.metadata or {}),
            )
            for row in rows
        ]
        async with self._pool.acquire() as conn:
            await conn.executemany(query, values)
        return len(values)

    async def upsert_gcp_costs(self, rows: list[GcpCostRow]) -> int:
        if not rows:
            return 0
        query = """
            INSERT INTO finance_gcp_costs_daily (
                day,
                gcp_service,
                sku,
                project_id,
                cost_usd,
                credits_usd,
                labels,
                updated_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, now())
            ON CONFLICT (day, gcp_service, sku, project_id) DO UPDATE
            SET
                cost_usd = EXCLUDED.cost_usd,
                credits_usd = EXCLUDED.credits_usd,
                labels = EXCLUDED.labels,
                updated_at = EXCLUDED.updated_at
        """
        values = [
            (
                row.day,
                row.gcp_service,
                row.sku,
                row.project_id,
                float(row.cost_usd),
                float(row.credits_usd),
                json.dumps(row.labels or {}),
            )
            for row in rows
        ]
        async with self._pool.acquire() as conn:
            await conn.executemany(query, values)
        return len(values)

    async def refresh_openrouter_usage(self, day: dt.date) -> list[OpenRouterUsageRow]:
        start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
        end = start + dt.timedelta(days=1)
        delete_query = "DELETE FROM finance_openrouter_usage_daily WHERE day = $1"
        rollup_query = """
            SELECT
                date_trunc('day', created_at)::date AS day,
                COALESCE(event_properties ->> 'model', 'unknown') AS model,
                COUNT(*) AS requests,
                COALESCE(SUM((event_properties ->> 'input_tokens')::integer), 0) AS prompt_tokens,
                COALESCE(SUM((event_properties ->> 'output_tokens')::integer), 0) AS completion_tokens,
                COALESCE(
                    SUM(
                        COALESCE(
                            (event_properties ->> 'total_tokens')::integer,
                            COALESCE((event_properties ->> 'input_tokens')::integer, 0) +
                            COALESCE((event_properties ->> 'output_tokens')::integer, 0)
                        )
                    ),
                    0
                ) AS total_tokens,
                COALESCE(SUM((event_properties ->> 'cost_usd')::numeric), 0) AS cost_usd,
                COALESCE(AVG(CASE WHEN event_properties ->> 'cache_hit' = 'true' THEN 1 ELSE 0 END), 0)
                    AS cache_hit_rate
            FROM search_telemetry
            WHERE created_at >= $1 AND created_at < $2
              AND event_name = 'openrouter_call_completed'
            GROUP BY 1, 2
            ORDER BY 2
        """
        insert_query = """
            INSERT INTO finance_openrouter_usage_daily (
                day,
                model,
                requests,
                prompt_tokens,
                completion_tokens,
                total_tokens,
                cost_usd,
                cache_hit_rate,
                updated_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, now())
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(delete_query, day)
            rows = await conn.fetch(rollup_query, start, end)
            usage_rows = [
                OpenRouterUsageRow(
                    day=row["day"],
                    model=row["model"],
                    requests=int(row["requests"] or 0),
                    prompt_tokens=int(row["prompt_tokens"] or 0),
                    completion_tokens=int(row["completion_tokens"] or 0),
                    total_tokens=int(row["total_tokens"] or 0),
                    cost_usd=float(row["cost_usd"] or 0),
                    cache_hit_rate=float(row["cache_hit_rate"] or 0),
                )
                for row in rows
            ]
            if usage_rows:
                await conn.executemany(
                    insert_query,
                    [
                        (
                            row.day,
                            row.model,
                            row.requests,
                            row.prompt_tokens,
                            row.completion_tokens,
                            row.total_tokens,
                            row.cost_usd,
                            row.cache_hit_rate,
                        )
                        for row in usage_rows
                    ],
                )
        return usage_rows

    async def fetch_gcp_cost_days(self) -> set[dt.date]:
        query = "SELECT DISTINCT day FROM finance_gcp_costs_daily"
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query)
        return {row["day"] for row in rows if row.get("day")}

    async def upsert_openrouter_usage(self, rows: list[OpenRouterUsageRow]) -> int:
        if not rows:
            return 0
        query = """
            INSERT INTO finance_openrouter_usage_daily (
                day,
                model,
                requests,
                prompt_tokens,
                completion_tokens,
                total_tokens,
                cost_usd,
                cache_hit_rate,
                updated_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, now())
            ON CONFLICT (day, model) DO UPDATE
            SET
                requests = EXCLUDED.requests,
                prompt_tokens = EXCLUDED.prompt_tokens,
                completion_tokens = EXCLUDED.completion_tokens,
                total_tokens = EXCLUDED.total_tokens,
                cost_usd = EXCLUDED.cost_usd,
                cache_hit_rate = EXCLUDED.cache_hit_rate,
                updated_at = EXCLUDED.updated_at
        """
        values = [
            (
                row.day,
                row.model,
                int(row.requests),
                int(row.prompt_tokens),
                int(row.completion_tokens),
                int(row.total_tokens),
                float(row.cost_usd),
                float(row.cache_hit_rate),
            )
            for row in rows
        ]
        async with self._pool.acquire() as conn:
            await conn.executemany(query, values)
        return len(values)
