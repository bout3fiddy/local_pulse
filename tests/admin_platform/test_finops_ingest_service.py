"""Tests for FinOps ingestion service."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from local_pulse.admin_platform.analytics_platform.repositories.finops_repository import OpenRouterUsageRow
from local_pulse.admin_platform.analytics_platform.services.finops_ingest_service import (
    FinOpsIngestService,
    FixedCostDefinition,
    _build_fixed_cost_rows,
    _fetch_billing_partition_bounds,
    _parse_openrouter_activity_item,
)
from local_pulse.shared.settings import settings


@pytest.mark.asyncio
async def test_finops_ingest_runs_gcp_and_openrouter(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "gcp_billing_project_id", "billing-project")
    monkeypatch.setattr(settings, "gcp_billing_dataset", "billing_dataset")
    monkeypatch.setattr(settings, "gcp_billing_table", "billing_table")
    monkeypatch.setattr(settings, "gcp_billing_account_id", "0000-0000-0000")
    monkeypatch.setattr(settings, "gcp_billing_access_token", "token")
    monkeypatch.setattr(settings, "openrouter_analytics_api_key", None)
    monkeypatch.setattr(settings, "supabase_management_api_key", "placeholder")
    monkeypatch.setattr(settings, "supabase_management_project_ref", "placeholder")
    monkeypatch.setattr(settings, "fixed_cost_openai_codex_monthly_eur", 229.0)
    monkeypatch.setattr(settings, "fixed_cost_cursor_bugbot_monthly_usd", 0.0)

    payload = {
        "schema": {
            "fields": [
                {"name": "day"},
                {"name": "gcp_service"},
                {"name": "sku"},
                {"name": "project_id"},
                {"name": "cost_usd"},
                {"name": "credits_usd"},
            ]
        },
        "rows": [
            {
                "f": [
                    {"v": "2026-01-18"},
                    {"v": "Compute Engine"},
                    {"v": "N1 Core"},
                    {"v": "proj-1"},
                    {"v": "12.34"},
                    {"v": "1.00"},
                ]
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.frankfurter.app" in url:
            return httpx.Response(
                200,
                json={"amount": 1, "base": "EUR", "date": "2026-01-18", "rates": {"USD": 1.1}},
            )
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)
    openrouter_rows = [
        OpenRouterUsageRow(
            day=day,
            model="openrouter/test-model",
            requests=2,
            prompt_tokens=100,
            completion_tokens=200,
            total_tokens=300,
            cost_usd=0.42,
            cache_hit_rate=0.0,
        )
    ]

    repo = MagicMock()
    repo.upsert_gcp_costs = AsyncMock(return_value=1)
    repo.refresh_openrouter_usage = AsyncMock(return_value=openrouter_rows)
    repo.upsert_finance_costs = AsyncMock(return_value=3)

    async with httpx.AsyncClient(transport=transport) as client:
        service = FinOpsIngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.upsert_gcp_costs.assert_awaited_once()
    repo.refresh_openrouter_usage.assert_awaited_once_with(day)
    repo.upsert_finance_costs.assert_awaited_once()

    assert result.gcp_cost_rows == 1
    assert result.openrouter_usage_rows == 1
    assert result.finance_cost_rows == 3


@pytest.mark.asyncio
async def test_finops_ingest_uses_openrouter_activity(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "gcp_billing_project_id", "billing-project")
    monkeypatch.setattr(settings, "gcp_billing_dataset", "billing_dataset")
    monkeypatch.setattr(settings, "gcp_billing_table", "billing_table")
    monkeypatch.setattr(settings, "gcp_billing_account_id", "0000-0000-0000")
    monkeypatch.setattr(settings, "gcp_billing_access_token", "token")
    monkeypatch.setattr(settings, "openrouter_analytics_api_key", "or-analytics-key")
    monkeypatch.setattr(settings, "openrouter_analytics_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(settings, "openrouter_analytics_days", 30)
    monkeypatch.setattr(settings, "supabase_management_api_key", "placeholder")
    monkeypatch.setattr(settings, "supabase_management_project_ref", "placeholder")
    monkeypatch.setattr(settings, "fixed_cost_openai_codex_monthly_eur", 229.0)
    monkeypatch.setattr(settings, "fixed_cost_cursor_bugbot_monthly_usd", 0.0)

    billing_payload = {
        "schema": {
            "fields": [
                {"name": "day"},
                {"name": "gcp_service"},
                {"name": "sku"},
                {"name": "project_id"},
                {"name": "cost_usd"},
                {"name": "credits_usd"},
            ]
        },
        "rows": [
            {
                "f": [
                    {"v": "2026-01-18"},
                    {"v": "Cloud Run"},
                    {"v": "CPU"},
                    {"v": "proj-1"},
                    {"v": "5.00"},
                    {"v": "0.25"},
                ]
            }
        ],
    }

    openrouter_payload = {
        "data": [
            {
                "date": "2026-01-18T00:00:00Z",
                "model": "openrouter/test-model",
                "requests": 2,
                "prompt_tokens": 100,
                "completion_tokens": 200,
                "reasoning_tokens": 0,
                "usage": 0.42,
            },
            {
                "date": "2026-01-17",
                "model": "openrouter/older-model",
                "requests": 1,
                "prompt_tokens": 50,
                "completion_tokens": 75,
                "reasoning_tokens": 0,
                "usage": 0.10,
            },
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "bigquery.googleapis.com" in url:
            return httpx.Response(200, json=billing_payload)
        if "openrouter.ai" in url:
            return httpx.Response(200, json=openrouter_payload)
        if "api.frankfurter.app" in url:
            return httpx.Response(
                200,
                json={"amount": 1, "base": "EUR", "date": "2026-01-18", "rates": {"USD": 1.1}},
            )
        raise AssertionError(f"Unexpected URL: {url}")

    transport = httpx.MockTransport(handler)

    repo = MagicMock()
    repo.upsert_gcp_costs = AsyncMock(return_value=1)
    repo.upsert_openrouter_usage = AsyncMock(return_value=2)
    repo.refresh_openrouter_usage = AsyncMock()
    repo.upsert_finance_costs = AsyncMock(return_value=3)

    async with httpx.AsyncClient(transport=transport) as client:
        service = FinOpsIngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.upsert_gcp_costs.assert_awaited_once()
    repo.upsert_openrouter_usage.assert_awaited_once()
    repo.refresh_openrouter_usage.assert_not_called()
    repo.upsert_finance_costs.assert_awaited_once()

    assert result.gcp_cost_rows == 1
    assert result.openrouter_usage_rows == 1
    assert result.finance_cost_rows == 3


@pytest.mark.asyncio
async def test_finops_partition_bounds_uses_query_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gcp_billing_project_id", "billing-project")
    monkeypatch.setattr(settings, "gcp_billing_dataset", "billing_dataset")
    monkeypatch.setattr(settings, "gcp_billing_table", "billing_table")
    monkeypatch.setattr(settings, "gcp_billing_access_token", "token")

    captured_payload: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "schema": {"fields": [{"name": "min_day"}, {"name": "max_day"}]},
                "rows": [{"f": [{"v": "2026-01-01"}, {"v": "2026-01-02"}]}],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        min_day, max_day = await _fetch_billing_partition_bounds(client)

    assert captured_payload["parameterMode"] == "NAMED"
    query_params = {param["name"]: param for param in captured_payload["queryParameters"]}
    assert query_params["table_name"]["parameterValue"]["value"] == "billing_table"
    assert "@table_name" in captured_payload["query"]
    assert "billing_table" not in captured_payload["query"]
    assert min_day == dt.date(2026, 1, 1)
    assert max_day == dt.date(2026, 1, 2)


@pytest.mark.asyncio
async def test_fetch_gcp_billing_uses_query_parameters_and_parses_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gcp_billing_project_id", "billing-project")
    monkeypatch.setattr(settings, "gcp_billing_dataset", "billing_dataset")
    monkeypatch.setattr(settings, "gcp_billing_table", "billing_table")
    monkeypatch.setattr(settings, "gcp_billing_account_id", "0000-0000-0000")
    monkeypatch.setattr(settings, "gcp_billing_access_token", "token")

    captured_payload: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "schema": {
                    "fields": [
                        {"name": "day"},
                        {"name": "gcp_service"},
                        {"name": "sku"},
                        {"name": "project_id"},
                        {"name": "cost_usd"},
                        {"name": "credits_usd"},
                    ]
                },
                "rows": [
                    {
                        "f": [
                            {"v": "2026-01-18"},
                            {"v": "Compute Engine"},
                            {"v": "N1 Core"},
                            {"v": "proj-1"},
                            {"v": "12.34"},
                            {"v": "1.00"},
                        ]
                    }
                ],
            },
        )

    service = FinOpsIngestService(MagicMock())
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        rows = await service._fetch_gcp_billing(client, dt.date(2026, 1, 18))

    assert len(rows) == 1
    row = rows[0]
    assert row.day == dt.date(2026, 1, 18)
    assert row.gcp_service == "Compute Engine"
    assert row.sku == "N1 Core"
    assert row.project_id == "proj-1"
    assert row.cost_usd == pytest.approx(12.34)
    assert row.credits_usd == pytest.approx(1.0)
    assert captured_payload["parameterMode"] == "NAMED"
    params = {item["name"]: item for item in captured_payload["queryParameters"]}
    assert params["target_day"]["parameterValue"]["value"] == "2026-01-18"
    assert params["billing_account_id"]["parameterValue"]["value"] == "0000-0000-0000"


@pytest.mark.asyncio
async def test_fetch_gcp_billing_range_skips_invalid_dates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gcp_billing_project_id", "billing-project")
    monkeypatch.setattr(settings, "gcp_billing_dataset", "billing_dataset")
    monkeypatch.setattr(settings, "gcp_billing_table", "billing_table")
    monkeypatch.setattr(settings, "gcp_billing_account_id", "0000-0000-0000")
    monkeypatch.setattr(settings, "gcp_billing_access_token", "token")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "schema": {
                    "fields": [
                        {"name": "day"},
                        {"name": "gcp_service"},
                        {"name": "sku"},
                        {"name": "project_id"},
                        {"name": "cost_usd"},
                        {"name": "credits_usd"},
                    ]
                },
                "rows": [
                    {
                        "f": [
                            {"v": "2026-01-17"},
                            {"v": "Cloud Run"},
                            {"v": "CPU"},
                            {"v": "proj-1"},
                            {"v": "5"},
                            {"v": "0.25"},
                        ]
                    },
                    {
                        "f": [
                            {"v": "invalid-date"},
                            {"v": "Cloud Run"},
                            {"v": "Memory"},
                            {"v": "proj-1"},
                            {"v": "4"},
                            {"v": "0.10"},
                        ]
                    },
                ],
            },
        )

    service = FinOpsIngestService(MagicMock())
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        rows = await service._fetch_gcp_billing_range(
            client,
            dt.date(2026, 1, 17),
            dt.date(2026, 1, 18),
        )

    assert len(rows) == 1
    assert rows[0].day == dt.date(2026, 1, 17)
    assert rows[0].gcp_service == "Cloud Run"


def test_build_fixed_cost_rows_handles_intervals_and_fx() -> None:
    day = dt.date(2026, 1, 18)
    fixed_costs = [
        FixedCostDefinition(
            vendor="openai",
            service="codex subscription",
            amount=31,
            currency="USD",
            interval="monthly",
        ),
        FixedCostDefinition(
            vendor="supabase",
            service="compute:ci_small",
            amount=1,
            currency="USD",
            interval="hourly",
        ),
        FixedCostDefinition(
            vendor="openai",
            service="codex eur",
            amount=10,
            currency="EUR",
            interval="monthly",
        ),
    ]

    rows = _build_fixed_cost_rows(day, fixed_costs, {"EUR": 2.0})

    assert rows[0].cost_usd == pytest.approx(1.0)
    assert rows[1].cost_usd == pytest.approx(24.0)
    assert rows[2].cost_usd == pytest.approx(20 / 31)


def test_parse_openrouter_activity_item_ignores_legacy_count_and_cost_fields() -> None:
    parsed = _parse_openrouter_activity_item(
        {
            "date": "2026-01-18T00:00:00Z",
            "model": "openrouter/test-model",
            "count": 3,
            "input_tokens": 99,
            "output_tokens": 101,
            "reasoning_tokens": 1,
            "cost": 0.75,
        }
    )

    assert parsed is not None
    assert parsed.day == dt.date(2026, 1, 18)
    assert parsed.model == "openrouter/test-model"
    assert parsed.requests == 0
    assert parsed.prompt_tokens == 0
    assert parsed.completion_tokens == 0
    assert parsed.reasoning_tokens == 1
    assert parsed.cost_usd == pytest.approx(0.0)


def test_parse_openrouter_activity_item_parses_canonical_fields() -> None:
    parsed = _parse_openrouter_activity_item(
        {
            "date": "2026-01-18T00:00:00Z",
            "model": "openrouter/test-model",
            "requests": 3,
            "prompt_tokens": 11,
            "completion_tokens": 22,
            "reasoning_tokens": 1,
            "usage": 0.75,
        }
    )

    assert parsed is not None
    assert parsed.day == dt.date(2026, 1, 18)
    assert parsed.model == "openrouter/test-model"
    assert parsed.requests == 3
    assert parsed.prompt_tokens == 11
    assert parsed.completion_tokens == 22
    assert parsed.reasoning_tokens == 1
    assert parsed.cost_usd == pytest.approx(0.75)


def test_parse_openrouter_activity_item_rejects_legacy_model_fields() -> None:
    parsed = _parse_openrouter_activity_item(
        {
            "date": "2026-01-18",
            "model_permaslug": "openrouter/legacy-model",
            "requests": 5,
            "usage": 1.5,
        }
    )

    assert parsed is None


def test_parse_openrouter_activity_item_rejects_blank_model() -> None:
    parsed = _parse_openrouter_activity_item(
        {
            "date": "",
            "day": "2026-01-18",
            "model": "   ",
            "model_permaslug": "openrouter/legacy-model",
            "requests": 5,
            "usage": 1.5,
        }
    )

    assert parsed is None
