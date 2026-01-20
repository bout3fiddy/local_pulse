"""FinOps ingestion service for costs and usage rollups."""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx

from apps.admin_platform.analytics_platform.repositories.finops_repository import (
    FinanceCostRow,
    FinOpsRepository,
    GcpCostRow,
    OpenRouterUsageRow,
)
from apps.shared.gcp_auth import build_auth_headers, get_access_token
from apps.shared.http_client import async_http_client, handle_http_error
from apps.shared.settings import settings


@dataclass(frozen=True)
class FinOpsIngestResult:
    day: dt.date
    gcp_cost_rows: int
    openrouter_usage_rows: int
    finance_cost_rows: int


@dataclass(frozen=True)
class OpenRouterUsageBundle:
    rows_for_day: list[OpenRouterUsageRow]
    all_rows: list[OpenRouterUsageRow]
    count_for_day: int


class FinOpsIngestService:
    """Fetches GCP billing and OpenRouter usage rollups."""

    def __init__(
        self,
        repository: FinOpsRepository,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._repository = repository
        self._http_client = http_client

    async def run_daily_ingest(self, day: dt.date) -> FinOpsIngestResult:
        self._ensure_configured()
        gcp_rows: list[GcpCostRow]
        openrouter_usage: OpenRouterUsageBundle
        async with self._client() as client:
            gcp_rows = await self._fetch_gcp_billing(client, day)
            openrouter_usage = await self._collect_openrouter_usage(client, day)

        gcp_cost_rows = await self._repository.upsert_gcp_costs(gcp_rows)

        finance_rows = _build_finance_cost_rows(day, gcp_rows, openrouter_usage.rows_for_day)
        if openrouter_usage.all_rows:
            extra_rows = [row for row in openrouter_usage.all_rows if row.day != day]
            finance_rows.extend(_build_openrouter_finance_rows(extra_rows))
        finance_cost_rows = await self._repository.upsert_finance_costs(finance_rows)

        return FinOpsIngestResult(
            day=day,
            gcp_cost_rows=gcp_cost_rows,
            openrouter_usage_rows=openrouter_usage.count_for_day,
            finance_cost_rows=finance_cost_rows,
        )

    def _ensure_configured(self) -> None:
        missing: list[str] = []
        for name, value in (
            ("GCP_BILLING_PROJECT_ID", settings.gcp_billing_project_id),
            ("GCP_BILLING_DATASET", settings.gcp_billing_dataset),
            ("GCP_BILLING_TABLE", settings.gcp_billing_table),
            ("GCP_BILLING_ACCOUNT_ID", settings.gcp_billing_account_id),
        ):
            if _is_placeholder(value):
                missing.append(name)
        if missing:
            raise RuntimeError("GCP billing ingest not configured. Set: " + ", ".join(missing))

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http_client is not None:
            yield self._http_client
            return
        async with async_http_client(timeout=30.0) as client:
            yield client

    async def _fetch_gcp_billing(self, client: httpx.AsyncClient, day: dt.date) -> list[GcpCostRow]:
        query = _build_billing_query(day)
        url = _bigquery_url()
        payload = {
            "query": query,
            "useLegacySql": False,
        }
        token = await _resolve_gcp_token()
        headers = build_auth_headers(token, _quota_project())
        try:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            handle_http_error(exc, "BigQuery billing query", {"url": url})
        data = response.json()
        rows = _parse_bq_rows(data)
        results: list[GcpCostRow] = []
        for row in rows:
            try:
                row_day = dt.date.fromisoformat(str(row.get("day")))
            except ValueError:
                continue
            results.append(
                GcpCostRow(
                    day=row_day,
                    gcp_service=str(row.get("gcp_service") or "unknown"),
                    sku=str(row.get("sku") or "unknown"),
                    project_id=str(row.get("project_id") or "unknown"),
                    cost_usd=float(row.get("cost_usd") or 0),
                    credits_usd=float(row.get("credits_usd") or 0),
                    labels={},
                )
            )
        return results

    async def _collect_openrouter_usage(
        self, client: httpx.AsyncClient, day: dt.date
    ) -> OpenRouterUsageBundle:
        if _use_openrouter_activity():
            activity_rows = await self._fetch_openrouter_activity(client)
            if activity_rows:
                await self._repository.upsert_openrouter_usage(activity_rows)
            rows_for_day = [row for row in activity_rows if row.day == day]
            return OpenRouterUsageBundle(
                rows_for_day=rows_for_day,
                all_rows=activity_rows,
                count_for_day=len(rows_for_day),
            )

        rows_for_day = await self._repository.refresh_openrouter_usage(day)
        return OpenRouterUsageBundle(
            rows_for_day=rows_for_day,
            all_rows=rows_for_day,
            count_for_day=len(rows_for_day),
        )

    async def _fetch_openrouter_activity(
        self, client: httpx.AsyncClient
    ) -> list[OpenRouterUsageRow]:
        url = _openrouter_activity_url()
        headers = _openrouter_activity_headers()
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            handle_http_error(exc, "OpenRouter activity request", {"url": url})
        payload = response.json()
        rows = _parse_openrouter_activity(payload)
        return _filter_recent_openrouter_rows(rows, settings.openrouter_analytics_days)


def _bigquery_url() -> str:
    project_id = settings.gcp_billing_project_id
    return f"https://bigquery.googleapis.com/bigquery/v2/projects/{project_id}/queries"


def _build_billing_query(day: dt.date) -> str:
    table_ref = (
        f"`{settings.gcp_billing_project_id}.{settings.gcp_billing_dataset}."
        f"{settings.gcp_billing_table}`"
    )
    return f"""
        SELECT
            DATE(usage_start_time) AS day,
            service.description AS gcp_service,
            sku.description AS sku,
            project.id AS project_id,
            SUM(cost) AS cost_usd,
            SUM(
                IFNULL(
                    (SELECT SUM(credit.amount) FROM UNNEST(credits) AS credit),
                    0
                )
            ) AS credits_usd
        FROM {table_ref}
        WHERE DATE(usage_start_time) = '{day.isoformat()}'
          AND billing_account_id = '{settings.gcp_billing_account_id}'
        GROUP BY day, gcp_service, sku, project_id
        ORDER BY cost_usd DESC
    """.strip()


def _parse_bq_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    schema = payload.get("schema", {})
    fields = schema.get("fields", [])
    rows = payload.get("rows", [])
    results: list[dict[str, Any]] = []
    for row in rows:
        values = row.get("f", [])
        record: dict[str, Any] = {}
        for idx, field in enumerate(fields):
            name = field.get("name")
            if not name:
                continue
            value = values[idx].get("v") if idx < len(values) else None
            record[name] = value
        results.append(record)
    return results


def _build_finance_cost_rows(
    day: dt.date,
    gcp_rows: list[GcpCostRow],
    openrouter_rows: list[OpenRouterUsageRow],
) -> list[FinanceCostRow]:
    finance_rows: list[FinanceCostRow] = []
    gcp_totals: dict[str, float] = {}
    gcp_credits: dict[str, float] = {}
    for row in gcp_rows:
        gcp_totals[row.gcp_service] = gcp_totals.get(row.gcp_service, 0.0) + row.cost_usd
        gcp_credits[row.gcp_service] = gcp_credits.get(row.gcp_service, 0.0) + row.credits_usd

    for service, total_cost in gcp_totals.items():
        finance_rows.append(
            FinanceCostRow(
                day=day,
                vendor="gcp",
                service=service,
                cost_usd=total_cost,
                currency="USD",
                metadata={"credits_usd": gcp_credits.get(service, 0.0)},
            )
        )

    for row in openrouter_rows:
        finance_rows.append(
            FinanceCostRow(
                day=day,
                vendor="openrouter",
                service=row.model,
                cost_usd=row.cost_usd,
                currency="USD",
                metadata={
                    "requests": row.requests,
                    "prompt_tokens": row.prompt_tokens,
                    "completion_tokens": row.completion_tokens,
                    "total_tokens": row.total_tokens,
                },
            )
        )

    return finance_rows


def _build_openrouter_finance_rows(rows: list[OpenRouterUsageRow]) -> list[FinanceCostRow]:
    finance_rows: list[FinanceCostRow] = []
    for row in rows:
        finance_rows.append(
            FinanceCostRow(
                day=row.day,
                vendor="openrouter",
                service=row.model,
                cost_usd=row.cost_usd,
                currency="USD",
                metadata={
                    "requests": row.requests,
                    "prompt_tokens": row.prompt_tokens,
                    "completion_tokens": row.completion_tokens,
                    "total_tokens": row.total_tokens,
                },
            )
        )
    return finance_rows


def _is_placeholder(value: str | None) -> bool:
    if not value:
        return True
    return "placeholder" in value.lower()


async def _resolve_gcp_token() -> str:
    token = settings.gcp_billing_access_token
    if token and not _is_placeholder(token):
        return token
    return await get_access_token(["https://www.googleapis.com/auth/cloud-platform"])


def _quota_project() -> str | None:
    project_id = settings.gcp_project_id_raw or settings.gcp_billing_project_id
    if _is_placeholder(project_id):
        return None
    return project_id


def _use_openrouter_activity() -> bool:
    return not _is_placeholder(settings.openrouter_analytics_api_key)


def _openrouter_activity_url() -> str:
    base = settings.openrouter_analytics_base_url.rstrip("/")
    return f"{base}/activity"


def _openrouter_activity_headers() -> dict[str, str]:
    api_key = settings.openrouter_analytics_api_key
    if _is_placeholder(api_key):
        raise RuntimeError(
            "OpenRouter analytics key not configured. Set OPENROUTER_ANALYTICS_API_KEY."
        )
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _parse_openrouter_activity(
    payload: dict[str, Any] | list[dict[str, Any]],
) -> list[OpenRouterUsageRow]:
    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []

    aggregates: dict[tuple[dt.date, str], dict[str, float | int]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        day_value = item.get("date") or item.get("day")
        try:
            day = dt.date.fromisoformat(str(day_value))
        except (TypeError, ValueError):
            continue

        model = str(
            item.get("model") or item.get("model_permaslug") or item.get("endpoint") or "unknown"
        )
        key = (day, model)
        if key not in aggregates:
            aggregates[key] = {
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "cost_usd": 0.0,
            }
        entry = aggregates[key]

        prompt_tokens = int(item.get("prompt_tokens") or 0)
        completion_tokens = int(item.get("completion_tokens") or 0)
        reasoning_tokens = int(item.get("reasoning_tokens") or 0)
        total_tokens = prompt_tokens + completion_tokens + reasoning_tokens

        entry["requests"] += int(item.get("requests") or 0)
        entry["prompt_tokens"] += prompt_tokens
        entry["completion_tokens"] += completion_tokens
        entry["total_tokens"] += total_tokens
        entry["cost_usd"] += float(item.get("usage") or 0)

    rows: list[OpenRouterUsageRow] = []
    for (day, model), entry in aggregates.items():
        rows.append(
            OpenRouterUsageRow(
                day=day,
                model=model,
                requests=int(entry["requests"]),
                prompt_tokens=int(entry["prompt_tokens"]),
                completion_tokens=int(entry["completion_tokens"]),
                total_tokens=int(entry["total_tokens"]),
                cost_usd=float(entry["cost_usd"]),
                cache_hit_rate=0.0,
            )
        )
    return rows


def _filter_recent_openrouter_rows(
    rows: list[OpenRouterUsageRow], days: int
) -> list[OpenRouterUsageRow]:
    if not rows:
        return []
    if days <= 0:
        return rows
    latest_day = max(row.day for row in rows)
    cutoff = latest_day - dt.timedelta(days=days - 1)
    return [row for row in rows if row.day >= cutoff]
