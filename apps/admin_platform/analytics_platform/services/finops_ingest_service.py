"""FinOps ingestion service for costs and usage rollups."""

from __future__ import annotations

import calendar
import datetime as dt
import logging
import re
from collections import defaultdict
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError

from apps.admin_platform.analytics_platform.repositories.finops_repository import (
    FinanceCostRow,
    FinOpsRepository,
    GcpCostRow,
    OpenRouterUsageRow,
)
from apps.admin_platform.analytics_platform.utils.dates import date_days_ago
from apps.shared.gcp_auth import build_auth_headers, get_access_token
from apps.shared.http_client import async_http_client, handle_http_error
from apps.shared.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FinOpsIngestResult:
    day: dt.date
    gcp_cost_rows: int
    openrouter_usage_rows: int
    finance_cost_rows: int
    mode: Literal["daily_ingest", "smart_backfill", "partial_refresh"] = "daily_ingest"
    degraded_reason: str | None = None


@dataclass(frozen=True)
class OpenRouterUsageBundle:
    rows_for_day: list[OpenRouterUsageRow]
    all_rows: list[OpenRouterUsageRow]
    count_for_day: int


@dataclass(frozen=True)
class FixedCostDefinition:
    vendor: str
    service: str
    amount: float
    currency: str
    interval: Literal["monthly", "hourly"]
    metadata: dict[str, Any] = dataclass_field(default_factory=dict)


class SupabasePrice(BaseModel):
    description: str
    type: Literal["fixed", "usage"]
    interval: Literal["monthly", "hourly"]
    amount: float


class SupabaseVariant(BaseModel):
    id: str | None = None
    name: str
    price: SupabasePrice


class SupabaseAddon(BaseModel):
    type: str
    variant: SupabaseVariant


class SupabaseAddonsResponse(BaseModel):
    selected_addons: list[SupabaseAddon] = []


class FinOpsBackfillUnavailableError(RuntimeError):
    """Raised when smart backfill cannot determine billing partition bounds."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(f"Smart backfill unavailable: {reason_code}")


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
        fixed_costs: list[FixedCostDefinition]
        fx_rates: dict[str, float]
        async with self._client() as client:
            gcp_rows = await self._fetch_gcp_billing(client, day)
            openrouter_usage = await self._collect_openrouter_usage(client, day)
            fixed_costs, fx_rates = await self._resolve_fixed_costs(client)

        gcp_cost_rows = await self._repository.upsert_gcp_costs(gcp_rows)

        finance_rows = _build_finance_cost_rows(day, gcp_rows, openrouter_usage.rows_for_day)
        finance_rows.extend(_build_fixed_cost_rows(day, fixed_costs, fx_rates))
        if openrouter_usage.all_rows:
            extra_rows = [row for row in openrouter_usage.all_rows if row.day != day]
            finance_rows.extend(_build_openrouter_finance_rows(extra_rows))
        finance_cost_rows = await self._repository.upsert_finance_costs(finance_rows)

        return FinOpsIngestResult(
            day=day,
            gcp_cost_rows=gcp_cost_rows,
            openrouter_usage_rows=openrouter_usage.count_for_day,
            finance_cost_rows=finance_cost_rows,
            mode="daily_ingest",
        )

    async def run_smart_backfill(
        self, *, allow_partial_refresh: bool = False
    ) -> FinOpsIngestResult:
        """Backfill missing GCP billing days and refresh OpenRouter usage."""
        self._ensure_configured()
        fixed_costs: list[FixedCostDefinition] = []
        fx_rates: dict[str, float] = {}
        async with self._client() as client:
            min_day, max_day = await _fetch_billing_partition_bounds(client)
            if not min_day or not max_day:
                if not allow_partial_refresh:
                    raise FinOpsBackfillUnavailableError("missing_partition_bounds")
                fallback_day = date_days_ago(1)
                openrouter_usage = await self._collect_openrouter_usage(client, fallback_day)
                fixed_costs, fx_rates = await self._resolve_fixed_costs(client)
                finance_rows = _build_openrouter_finance_rows(openrouter_usage.all_rows)
                finance_rows.extend(_build_fixed_cost_rows(fallback_day, fixed_costs, fx_rates))
                finance_cost_rows = await self._repository.upsert_finance_costs(finance_rows)
                return FinOpsIngestResult(
                    day=fallback_day,
                    gcp_cost_rows=0,
                    openrouter_usage_rows=openrouter_usage.count_for_day,
                    finance_cost_rows=finance_cost_rows,
                    mode="partial_refresh",
                    degraded_reason="missing_partition_bounds",
                )

            existing_days = await self._repository.fetch_gcp_cost_days()
            missing_days = _compute_missing_days(min_day, max_day, existing_days)

            gcp_rows: list[GcpCostRow] = []
            if missing_days:
                gcp_rows = await self._fetch_gcp_billing_range(
                    client, min(missing_days), max(missing_days)
                )
                gcp_rows = [row for row in gcp_rows if row.day in missing_days]

            openrouter_usage = await self._collect_openrouter_usage(client, max_day)
            fixed_costs, fx_rates = await self._resolve_fixed_costs(client)

        gcp_cost_rows = await self._repository.upsert_gcp_costs(gcp_rows)

        gcp_by_day = _group_rows_by_day(gcp_rows)
        openrouter_by_day = _group_rows_by_day(openrouter_usage.all_rows)
        all_days = sorted(set(gcp_by_day) | set(openrouter_by_day))

        finance_rows: list[FinanceCostRow] = []
        for day in all_days:
            finance_rows.extend(
                _build_finance_cost_rows(
                    day,
                    gcp_by_day.get(day, []),
                    openrouter_by_day.get(day, []),
                )
            )
            finance_rows.extend(_build_fixed_cost_rows(day, fixed_costs, fx_rates))

        finance_cost_rows = await self._repository.upsert_finance_costs(finance_rows)

        return FinOpsIngestResult(
            day=max_day,
            gcp_cost_rows=gcp_cost_rows,
            openrouter_usage_rows=len(openrouter_usage.all_rows),
            finance_cost_rows=finance_cost_rows,
            mode="smart_backfill",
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
        query = _build_billing_query()
        payload = _build_query_payload(
            query,
            [
                _query_param("target_day", "DATE", day.isoformat()),
                _query_param("billing_account_id", "STRING", settings.gcp_billing_account_id),
            ],
        )
        url = _bigquery_url()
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

    async def _fetch_gcp_billing_range(
        self, client: httpx.AsyncClient, start: dt.date, end: dt.date
    ) -> list[GcpCostRow]:
        query = _build_billing_range_query()
        payload = _build_query_payload(
            query,
            [
                _query_param("start_day", "DATE", start.isoformat()),
                _query_param("end_day", "DATE", end.isoformat()),
                _query_param("billing_account_id", "STRING", settings.gcp_billing_account_id),
            ],
        )
        url = _bigquery_url()
        token = await _resolve_gcp_token()
        headers = build_auth_headers(token, _quota_project())
        try:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            handle_http_error(exc, "BigQuery billing query (range)", {"url": url})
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

    async def _resolve_fixed_costs(
        self, client: httpx.AsyncClient
    ) -> tuple[list[FixedCostDefinition], dict[str, float]]:
        fixed_costs = _build_manual_fixed_costs()
        supabase_costs = await self._fetch_supabase_billing_addons(client)
        if supabase_costs:
            fixed_costs.extend(supabase_costs)
        fx_rates = await _resolve_fx_rates(client, fixed_costs)
        return fixed_costs, fx_rates

    async def _fetch_supabase_billing_addons(
        self, client: httpx.AsyncClient
    ) -> list[FixedCostDefinition]:
        if not _use_supabase_billing():
            return []
        url = _supabase_billing_addons_url()
        headers = _supabase_billing_headers()
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            handle_http_error(exc, "Supabase billing addons request", {"url": url})
        payload = response.json()
        return _parse_supabase_addons(payload)


def _build_manual_fixed_costs() -> list[FixedCostDefinition]:
    fixed_costs: list[FixedCostDefinition] = []
    codex_cost = settings.fixed_cost_openai_codex_monthly_eur
    if codex_cost and codex_cost > 0:
        fixed_costs.append(
            FixedCostDefinition(
                vendor="openai",
                service="codex subscription",
                amount=float(codex_cost),
                currency="EUR",
                interval="monthly",
                metadata={"source": "manual"},
            )
        )
    cursor_cost = settings.fixed_cost_cursor_bugbot_monthly_usd
    if cursor_cost and cursor_cost > 0:
        fixed_costs.append(
            FixedCostDefinition(
                vendor="cursor",
                service="bugbot subscription",
                amount=float(cursor_cost),
                currency="USD",
                interval="monthly",
                metadata={"source": "manual"},
            )
        )
    return fixed_costs


def _parse_supabase_addons(payload: dict[str, Any]) -> list[FixedCostDefinition]:
    try:
        parsed = SupabaseAddonsResponse.model_validate(payload)
    except ValidationError as exc:
        raise ValueError("Supabase billing addons response validation failed.") from exc
    fixed_costs: list[FixedCostDefinition] = []
    for addon in parsed.selected_addons:
        price = addon.variant.price
        if price.type != "fixed":
            continue
        amount = float(price.amount or 0)
        if amount <= 0:
            continue
        addon_type = addon.type or "addon"
        variant_id = addon.variant.id or addon.variant.name
        service = f"{addon_type}:{variant_id}"
        fixed_costs.append(
            FixedCostDefinition(
                vendor="supabase",
                service=service,
                amount=amount,
                currency="USD",
                interval=price.interval,
                metadata={
                    "source": "supabase_management_api",
                    "addon_type": addon_type,
                    "variant_id": addon.variant.id,
                    "variant_name": addon.variant.name,
                    "price_description": price.description,
                    "price_interval": price.interval,
                },
            )
        )
    return fixed_costs


async def _resolve_fx_rates(
    client: httpx.AsyncClient, fixed_costs: list[FixedCostDefinition]
) -> dict[str, float]:
    currencies = {cost.currency.upper() for cost in fixed_costs if cost.currency.upper() != "USD"}
    if not currencies:
        return {}
    fx_rates: dict[str, float] = {}
    if "EUR" in currencies:
        fx_rates["EUR"] = await _fetch_ecb_eur_usd_rate(client)
    for currency in currencies - {"EUR"}:
        logger.warning("Unsupported fixed cost currency: %s", currency)
    return fx_rates


async def _fetch_ecb_eur_usd_rate(client: httpx.AsyncClient) -> float:
    url = settings.ecb_fx_rates_url
    try:
        response = await client.get(url)
        response.raise_for_status()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "ECB FX rates request", {"url": url})
    payload = response.json()
    rate = payload.get("rates", {}).get("USD")
    if not rate:
        raise ValueError("FX rate response missing USD rate.")
    return float(rate)


def _build_fixed_cost_rows(
    day: dt.date, fixed_costs: list[FixedCostDefinition], fx_rates: dict[str, float]
) -> list[FinanceCostRow]:
    rows: list[FinanceCostRow] = []
    for cost in fixed_costs:
        amount_usd, fx_rate = _convert_amount_to_usd(cost.amount, cost.currency, fx_rates)
        if amount_usd is None:
            logger.warning(
                "Skipping fixed cost without FX rate: vendor=%s service=%s currency=%s",
                cost.vendor,
                cost.service,
                cost.currency,
            )
            continue
        try:
            daily_amount = _daily_fixed_cost_amount(day, amount_usd, cost.interval)
        except ValueError:
            logger.warning(
                "Skipping fixed cost with unsupported interval: vendor=%s service=%s interval=%s",
                cost.vendor,
                cost.service,
                cost.interval,
            )
            continue
        metadata = dict(cost.metadata)
        metadata.update(
            {
                "billing_interval": cost.interval,
                "source_currency": cost.currency,
                "source_amount": cost.amount,
            }
        )
        if fx_rate and cost.currency.upper() != "USD":
            metadata["fx_rate"] = fx_rate
        rows.append(
            FinanceCostRow(
                day=day,
                vendor=cost.vendor,
                service=cost.service,
                cost_usd=daily_amount,
                currency="USD",
                metadata=metadata,
            )
        )
    return rows


def _daily_fixed_cost_amount(day: dt.date, amount_usd: float, interval: str) -> float:
    if interval == "monthly":
        return amount_usd / _days_in_month(day)
    if interval == "hourly":
        return amount_usd * 24
    raise ValueError(f"Unsupported billing interval: {interval}")


def _convert_amount_to_usd(
    amount: float, currency: str, fx_rates: dict[str, float]
) -> tuple[float | None, float | None]:
    currency_code = currency.upper()
    if currency_code == "USD":
        return amount, None
    rate = fx_rates.get(currency_code)
    if not rate:
        return None, None
    return amount * rate, rate


def _days_in_month(day: dt.date) -> int:
    return calendar.monthrange(day.year, day.month)[1]


def _bigquery_url() -> str:
    project_id = settings.gcp_billing_project_id
    return f"https://bigquery.googleapis.com/bigquery/v2/projects/{project_id}/queries"


_BQ_PROJECT_RE = re.compile(r"^[A-Za-z0-9-]+$")
_BQ_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _validate_bq_project_id(value: str) -> str:
    if not value or not _BQ_PROJECT_RE.match(value):
        raise ValueError("Invalid BigQuery project id")
    return value


def _validate_bq_identifier(value: str, label: str) -> str:
    if not value or not _BQ_IDENTIFIER_RE.match(value):
        raise ValueError(f"Invalid BigQuery {label}")
    return value


def _build_billing_table_ref() -> str:
    project_id = _validate_bq_project_id(settings.gcp_billing_project_id)
    dataset = _validate_bq_identifier(settings.gcp_billing_dataset, "dataset")
    table = _validate_bq_identifier(settings.gcp_billing_table, "table")
    return f"`{project_id}.{dataset}.{table}`"


def _query_param(name: str, param_type: str, value: str) -> dict[str, Any]:
    return {
        "name": name,
        "parameterType": {"type": param_type},
        "parameterValue": {"value": value},
    }


def _build_query_payload(
    query: str, parameters: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "query": query,
        "useLegacySql": False,
    }
    if parameters:
        payload["parameterMode"] = "NAMED"
        payload["queryParameters"] = parameters
    return payload


def _build_billing_query() -> str:
    table_ref = _build_billing_table_ref()
    query_template = """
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
        WHERE DATE(usage_start_time) = @target_day
          AND billing_account_id = @billing_account_id
        GROUP BY day, gcp_service, sku, project_id
        ORDER BY cost_usd DESC
    """
    return query_template.format(table_ref=table_ref).strip()


def _build_billing_range_query() -> str:
    table_ref = _build_billing_table_ref()
    query_template = """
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
        WHERE DATE(usage_start_time) BETWEEN @start_day AND @end_day
          AND billing_account_id = @billing_account_id
        GROUP BY day, gcp_service, sku, project_id
        ORDER BY day, cost_usd DESC
    """
    return query_template.format(table_ref=table_ref).strip()


async def _fetch_billing_partition_bounds(
    client: httpx.AsyncClient,
) -> tuple[dt.date | None, dt.date | None]:
    table_name = settings.gcp_billing_table
    project_id = _validate_bq_project_id(settings.gcp_billing_project_id)
    dataset = _validate_bq_identifier(settings.gcp_billing_dataset, "dataset")
    table_ref = f"`{project_id}.{dataset}.INFORMATION_SCHEMA.PARTITIONS`"
    query_template = """
        SELECT
            MIN(PARSE_DATE('%Y%m%d', partition_id)) AS min_day,
            MAX(PARSE_DATE('%Y%m%d', partition_id)) AS max_day
        FROM {table_ref}
        WHERE table_name = @table_name
          AND partition_id NOT IN ('__NULL__', '')
    """
    query = query_template.format(table_ref=table_ref).strip()
    payload = _build_query_payload(
        query,
        [
            _query_param("table_name", "STRING", table_name),
        ],
    )
    url = _bigquery_url()
    token = await _resolve_gcp_token()
    headers = build_auth_headers(token, _quota_project())
    try:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "BigQuery billing partitions query", {"url": url})
    rows = _parse_bq_rows(response.json())
    if not rows:
        return None, None
    row = rows[0]
    return _parse_iso_date(row.get("min_day")), _parse_iso_date(row.get("max_day"))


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


def _parse_iso_date(value: Any) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        return None


def _compute_missing_days(
    min_day: dt.date, max_day: dt.date, existing: set[dt.date]
) -> list[dt.date]:
    missing: list[dt.date] = []
    current = min_day
    while current <= max_day:
        if current not in existing:
            missing.append(current)
        current += dt.timedelta(days=1)
    return missing


def _group_rows_by_day(rows: Iterable[Any]) -> dict[dt.date, list[Any]]:
    grouped: dict[dt.date, list[Any]] = defaultdict(list)
    for row in rows:
        grouped[row.day].append(row)
    return grouped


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


def _use_supabase_billing() -> bool:
    return not _is_placeholder(settings.supabase_management_api_key) and not _is_placeholder(
        settings.supabase_management_project_ref
    )


def _supabase_billing_addons_url() -> str:
    base_url = settings.supabase_management_api_url.rstrip("/")
    project_ref = settings.supabase_management_project_ref
    if _is_placeholder(project_ref):
        raise RuntimeError("Supabase management project ref not configured.")
    return f"{base_url}/v1/projects/{project_ref}/billing/addons"


def _supabase_billing_headers() -> dict[str, str]:
    api_key = settings.supabase_management_api_key
    if _is_placeholder(api_key):
        raise RuntimeError("Supabase management API key not configured.")
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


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
            "OpenRouter activity key not configured. Set OPENROUTER_PROVISIONING_KEY."
        )
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _parse_openrouter_activity(
    payload: dict[str, Any] | list[dict[str, Any]],
) -> list[OpenRouterUsageRow]:
    items = _extract_openrouter_activity_items(payload)
    if not items:
        return []

    aggregates: dict[tuple[dt.date, str], dict[str, float | int]] = {}
    degraded_rows = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        parsed = _parse_openrouter_activity_item(item)
        if parsed is None:
            degraded_rows += 1
            continue

        day, model, requests, prompt_tokens, completion_tokens, reasoning_tokens, cost_usd = parsed
        model_name = model or "unknown"
        total_tokens = prompt_tokens + completion_tokens + reasoning_tokens
        key = (day, model_name)
        if key not in aggregates:
            aggregates[key] = {
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "cost_usd": 0.0,
            }
        entry = aggregates[key]

        entry["requests"] += requests
        entry["prompt_tokens"] += prompt_tokens
        entry["completion_tokens"] += completion_tokens
        entry["total_tokens"] += total_tokens
        entry["cost_usd"] += cost_usd

    if degraded_rows:
        logger.warning(
            "OpenRouter activity parser skipped %s row(s) due to unsupported payload schema.",
            degraded_rows,
        )

    rows: list[OpenRouterUsageRow] = []
    for (day, model_name), entry in aggregates.items():
        rows.append(
            OpenRouterUsageRow(
                day=day,
                model=model_name,
                requests=int(entry["requests"]),
                prompt_tokens=int(entry["prompt_tokens"]),
                completion_tokens=int(entry["completion_tokens"]),
                total_tokens=int(entry["total_tokens"]),
                cost_usd=float(entry["cost_usd"]),
                cache_hit_rate=0.0,
            )
        )
    return rows


def _parse_openrouter_activity_item(
    item: dict[str, Any],
) -> tuple[dt.date, str, int, int, int, int, float] | None:
    parsed_current = _parse_openrouter_activity_item_current(item)
    if parsed_current is not None:
        return parsed_current

    parsed_legacy = _parse_openrouter_activity_item_legacy(item)
    if parsed_legacy is not None:
        return parsed_legacy
    return None


def _parse_openrouter_activity_item_current(
    item: dict[str, Any],
) -> tuple[dt.date, str, int, int, int, int, float] | None:
    day = _parse_activity_day(item.get("date"))
    model = item.get("model")
    if day is None or model is None:
        return None

    return (
        day,
        str(model),
        _int_value(_coalesce_field(item, "requests", "count")),
        _int_value(_coalesce_field(item, "prompt_tokens", "input_tokens")),
        _int_value(_coalesce_field(item, "completion_tokens", "output_tokens")),
        _int_value(item.get("reasoning_tokens")),
        _parse_usage_cost(_coalesce_field(item, "usage", "cost")),
    )


def _parse_openrouter_activity_item_legacy(
    item: dict[str, Any],
) -> tuple[dt.date, str, int, int, int, int, float] | None:
    day = _parse_activity_day(item.get("day") or item.get("timestamp"))
    model = (
        item.get("model_permaslug")
        or item.get("model_slug")
        or item.get("provider_model")
        or item.get("endpoint")
    )
    if day is None or model is None:
        return None

    return (
        day,
        str(model),
        _int_value(item.get("count")),
        _int_value(item.get("input_tokens")),
        _int_value(item.get("output_tokens")),
        _int_value(item.get("reasoning_tokens")),
        _parse_usage_cost(item.get("cost")),
    )


def _extract_openrouter_activity_items(
    payload: dict[str, Any] | list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("data", "items", "activity", "rows", "results"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            for child_key in ("items", "activity", "rows", "results"):
                child = value.get(child_key)
                if isinstance(child, list):
                    return child
    return []


def _parse_activity_day(value: Any) -> dt.date | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return dt.datetime.fromtimestamp(float(value), tz=dt.timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return dt.date.fromisoformat(text[:10])
        except ValueError:
            pass
        try:
            return dt.datetime.fromisoformat(text).date()
        except ValueError:
            return None
    return None


def _coalesce_field(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = item.get(key)
        if value is not None:
            return value
    return None


def _int_value(value: Any) -> int:
    if value is None:
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _parse_usage_cost(value: Any) -> float:
    if isinstance(value, dict):
        for key in ("cost", "total", "usd", "amount"):
            if key in value:
                return _parse_usage_cost(value.get(key))
        return 0.0
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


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
