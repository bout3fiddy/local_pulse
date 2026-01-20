"""Tests for FinOps ingestion service."""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from apps.admin_platform.analytics_platform.repositories.finops_repository import OpenRouterUsageRow
from apps.admin_platform.analytics_platform.services.finops_ingest_service import FinOpsIngestService
from apps.shared.settings import settings


@pytest.mark.asyncio
async def test_finops_ingest_runs_gcp_and_openrouter(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "gcp_billing_project_id", "billing-project")
    monkeypatch.setattr(settings, "gcp_billing_dataset", "billing_dataset")
    monkeypatch.setattr(settings, "gcp_billing_table", "billing_table")
    monkeypatch.setattr(settings, "gcp_billing_account_id", "0000-0000-0000")
    monkeypatch.setattr(settings, "gcp_billing_access_token", "token")
    monkeypatch.setattr(settings, "openrouter_analytics_api_key", None)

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
    repo.upsert_finance_costs = AsyncMock(return_value=2)

    async with httpx.AsyncClient(transport=transport) as client:
        service = FinOpsIngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.upsert_gcp_costs.assert_awaited_once()
    repo.refresh_openrouter_usage.assert_awaited_once_with(day)
    repo.upsert_finance_costs.assert_awaited_once()

    assert result.gcp_cost_rows == 1
    assert result.openrouter_usage_rows == 1
    assert result.finance_cost_rows == 2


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
                "input_tokens": 100,
                "output_tokens": 200,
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
        raise AssertionError(f"Unexpected URL: {url}")

    transport = httpx.MockTransport(handler)

    repo = MagicMock()
    repo.upsert_gcp_costs = AsyncMock(return_value=1)
    repo.upsert_openrouter_usage = AsyncMock(return_value=2)
    repo.refresh_openrouter_usage = AsyncMock()
    repo.upsert_finance_costs = AsyncMock(return_value=2)

    async with httpx.AsyncClient(transport=transport) as client:
        service = FinOpsIngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.upsert_gcp_costs.assert_awaited_once()
    repo.upsert_openrouter_usage.assert_awaited_once()
    repo.refresh_openrouter_usage.assert_not_called()
    repo.upsert_finance_costs.assert_awaited_once()

    assert result.gcp_cost_rows == 1
    assert result.openrouter_usage_rows == 1
    assert result.finance_cost_rows == 2
