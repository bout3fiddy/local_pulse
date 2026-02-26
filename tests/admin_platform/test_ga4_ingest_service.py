"""Tests for GA4 ingestion service."""

from __future__ import annotations

import datetime as dt
import json
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from local_pulse.admin_platform.analytics_platform.services.ga4_ingest_service import (
    Ga4IngestService,
    Ga4PayloadSchemaError,
    _build_ga_acquisition_row,
    _build_ga_geo_device_row,
    _normalize_ga_row,
)
from local_pulse.shared.settings import settings


@pytest.mark.asyncio
async def test_ga4_ingest_runs_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "ga4_property_id", "123456")
    monkeypatch.setattr(settings, "ga4_access_token", "token")
    monkeypatch.setattr(settings, "ga4_api_base_url", "https://analyticsdata.example/v1beta")

    acquisition_payload = {
        "dimensionHeaders": [
            {"name": "sessionSource"},
            {"name": "sessionMedium"},
            {"name": "sessionCampaignName"},
        ],
        "metricHeaders": [
            {"name": "sessions"},
            {"name": "activeUsers"},
            {"name": "newUsers"},
            {"name": "engagedSessions"},
            {"name": "averageSessionDuration"},
        ],
        "rows": [
            {
                "dimensionValues": [
                    {"value": "google"},
                    {"value": "organic"},
                    {"value": "(not set)"},
                ],
                "metricValues": [
                    {"value": "100"},
                    {"value": "80"},
                    {"value": "50"},
                    {"value": "60"},
                    {"value": "120"},
                ],
            }
        ],
    }
    geo_payload = {
        "dimensionHeaders": [
            {"name": "country"},
            {"name": "region"},
            {"name": "deviceCategory"},
        ],
        "metricHeaders": [
            {"name": "sessions"},
            {"name": "activeUsers"},
        ],
        "rows": [
            {
                "dimensionValues": [
                    {"value": "Netherlands"},
                    {"value": "North Holland"},
                    {"value": "mobile"},
                ],
                "metricValues": [
                    {"value": "40"},
                    {"value": "35"},
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        dimensions = [d["name"] for d in body.get("dimensions", [])]
        if "sessionSource" in dimensions:
            return httpx.Response(200, json=acquisition_payload)
        return httpx.Response(200, json=geo_payload)

    transport = httpx.MockTransport(handler)
    repo = MagicMock()
    repo.replace_acquisition = AsyncMock(return_value=1)
    repo.replace_geo_device = AsyncMock(return_value=1)

    async with httpx.AsyncClient(transport=transport) as client:
        service = Ga4IngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.replace_acquisition.assert_awaited_once()
    repo.replace_geo_device.assert_awaited_once()
    assert result.acquisition_rows == 1
    assert result.geo_rows == 1


@pytest.mark.asyncio
async def test_ga4_ingest_preserves_empty_dimension_values(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "ga4_property_id", "123456")
    monkeypatch.setattr(settings, "ga4_access_token", "token")
    monkeypatch.setattr(settings, "ga4_api_base_url", "https://analyticsdata.example/v1beta")

    acquisition_payload = {
        "dimensionHeaders": [
            {"name": "sessionSource"},
            {"name": "sessionMedium"},
            {"name": "sessionCampaignName"},
        ],
        "metricHeaders": [
            {"name": "sessions"},
            {"name": "activeUsers"},
            {"name": "newUsers"},
            {"name": "engagedSessions"},
            {"name": "averageSessionDuration"},
        ],
        "rows": [
            {
                "dimensionValues": [
                    {"value": ""},
                    {"value": ""},
                    {"value": ""},
                ],
                "metricValues": [
                    {"value": "10"},
                    {"value": "8"},
                    {"value": "5"},
                    {"value": "6"},
                    {"value": "120"},
                ],
            }
        ],
    }
    geo_payload = {
        "dimensionHeaders": [
            {"name": "country"},
            {"name": "region"},
            {"name": "deviceCategory"},
        ],
        "metricHeaders": [
            {"name": "sessions"},
            {"name": "activeUsers"},
        ],
        "rows": [
            {
                "dimensionValues": [
                    {"value": ""},
                    {"value": ""},
                    {"value": ""},
                ],
                "metricValues": [
                    {"value": "4"},
                    {"value": "3"},
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        dimensions = [d["name"] for d in body.get("dimensions", [])]
        if "sessionSource" in dimensions:
            return httpx.Response(200, json=acquisition_payload)
        return httpx.Response(200, json=geo_payload)

    transport = httpx.MockTransport(handler)
    repo = MagicMock()
    repo.replace_acquisition = AsyncMock(return_value=1)
    repo.replace_geo_device = AsyncMock(return_value=1)

    async with httpx.AsyncClient(transport=transport) as client:
        service = Ga4IngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    acquisition_rows = repo.replace_acquisition.await_args.args[1]
    geo_rows = repo.replace_geo_device.await_args.args[1]

    assert result.acquisition_rows == 1
    assert result.geo_rows == 1
    assert len(acquisition_rows) == 1
    assert len(geo_rows) == 1
    assert acquisition_rows[0].source == ""
    assert acquisition_rows[0].medium == ""
    assert acquisition_rows[0].campaign == ""
    assert geo_rows[0].country == ""
    assert geo_rows[0].region == ""
    assert geo_rows[0].device_category == ""


@pytest.mark.asyncio
async def test_ga4_ingest_allows_empty_rows_without_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "ga4_property_id", "123456")
    monkeypatch.setattr(settings, "ga4_access_token", "token")
    monkeypatch.setattr(settings, "ga4_api_base_url", "https://analyticsdata.example/v1beta")

    empty_payload = {"rows": []}

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=empty_payload)

    transport = httpx.MockTransport(handler)
    repo = MagicMock()
    repo.replace_acquisition = AsyncMock(return_value=0)
    repo.replace_geo_device = AsyncMock(return_value=0)

    async with httpx.AsyncClient(transport=transport) as client:
        service = Ga4IngestService(repo, http_client=client)
        result = await service.run_daily_ingest(day)

    repo.replace_acquisition.assert_awaited_once()
    repo.replace_geo_device.assert_awaited_once()
    assert repo.replace_acquisition.await_args.args[1] == []
    assert repo.replace_geo_device.await_args.args[1] == []
    assert result.acquisition_rows == 0
    assert result.geo_rows == 0


@pytest.mark.asyncio
async def test_ga4_ingest_rejects_header_order_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    day = dt.date(2026, 1, 18)
    monkeypatch.setattr(settings, "ga4_property_id", "123456")
    monkeypatch.setattr(settings, "ga4_access_token", "token")
    monkeypatch.setattr(settings, "ga4_api_base_url", "https://analyticsdata.example/v1beta")

    acquisition_payload = {
        "dimensionHeaders": [
            {"name": "sessionMedium"},
            {"name": "sessionSource"},
            {"name": "sessionCampaignName"},
        ],
        "metricHeaders": [
            {"name": "sessions"},
            {"name": "activeUsers"},
            {"name": "newUsers"},
            {"name": "engagedSessions"},
            {"name": "averageSessionDuration"},
        ],
        "rows": [
            {
                "dimensionValues": [
                    {"value": "organic"},
                    {"value": "google"},
                    {"value": "(not set)"},
                ],
                "metricValues": [
                    {"value": "100"},
                    {"value": "80"},
                    {"value": "50"},
                    {"value": "60"},
                    {"value": "120"},
                ],
            }
        ],
    }
    geo_payload = {
        "dimensionHeaders": [
            {"name": "country"},
            {"name": "region"},
            {"name": "deviceCategory"},
        ],
        "metricHeaders": [
            {"name": "sessions"},
            {"name": "activeUsers"},
        ],
        "rows": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        dimensions = [d["name"] for d in body.get("dimensions", [])]
        if "sessionSource" in dimensions:
            return httpx.Response(200, json=acquisition_payload)
        return httpx.Response(200, json=geo_payload)

    transport = httpx.MockTransport(handler)
    repo = MagicMock()
    repo.replace_acquisition = AsyncMock(return_value=0)
    repo.replace_geo_device = AsyncMock(return_value=0)

    async with httpx.AsyncClient(transport=transport) as client:
        service = Ga4IngestService(repo, http_client=client)
        with pytest.raises(Ga4PayloadSchemaError, match="header order mismatch"):
            await service.run_daily_ingest(day)


def test_normalize_ga_row_builds_typed_record() -> None:
    normalized = _normalize_ga_row(
        {
            "dimensionValues": [{"value": "google"}, {"value": "organic"}],
            "metricValues": [{"value": "10"}, {"value": "8"}],
        },
        row_index=0,
        report_name="test_report",
        dimension_count=2,
        metric_count=2,
    )

    record = normalized.as_record(
        dimension_headers=["sessionSource", "sessionMedium"],
        metric_headers=["sessions", "activeUsers"],
    )
    assert record == {
        "sessionSource": "google",
        "sessionMedium": "organic",
        "sessions": "10",
        "activeUsers": "8",
    }


def test_build_ga_acquisition_row_uses_dimension_metric_factories() -> None:
    row = {
        "sessionSource": "google",
        "sessionMedium": "organic",
        "sessionCampaignName": "brand",
        "sessions": "100",
        "activeUsers": "80",
        "newUsers": "50",
        "engagedSessions": "60",
        "averageSessionDuration": "120.5",
    }

    parsed = _build_ga_acquisition_row(dt.date(2026, 1, 18), row)

    assert parsed.source == "google"
    assert parsed.medium == "organic"
    assert parsed.campaign == "brand"
    assert parsed.sessions == 100
    assert parsed.active_users == 80
    assert parsed.new_users == 50
    assert parsed.engaged_sessions == 60
    assert parsed.avg_session_duration == pytest.approx(120.5)


def test_build_ga_geo_device_row_raises_on_invalid_metric_value() -> None:
    with pytest.raises(Ga4PayloadSchemaError, match="sessions"):
        _build_ga_geo_device_row(
            dt.date(2026, 1, 18),
            {
                "country": "Netherlands",
                "region": "North Holland",
                "deviceCategory": "mobile",
                "sessions": "not-a-number",
                "activeUsers": "20",
            },
        )
