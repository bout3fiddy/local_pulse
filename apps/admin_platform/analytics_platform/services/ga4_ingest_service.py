"""GA4 ingestion service for acquisition rollups."""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx

from apps.admin_platform.analytics_platform.repositories.ga_repository import (
    GaAcquisitionRow,
    GaGeoDeviceRow,
    GaRepository,
)
from apps.shared.gcp_auth import build_auth_headers, get_access_token
from apps.shared.http_client import async_http_client, handle_http_error
from apps.shared.settings import settings


@dataclass(frozen=True)
class Ga4IngestResult:
    day: dt.date
    acquisition_rows: int
    geo_rows: int


class Ga4IngestService:
    """Fetches GA4 data and stores daily rollups."""

    def __init__(
        self,
        repository: GaRepository,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._repository = repository
        self._http_client = http_client

    async def run_daily_ingest(self, day: dt.date) -> Ga4IngestResult:
        self._ensure_configured()
        async with self._client() as client:
            acquisition_rows = await self._fetch_acquisition(client, day)
            geo_rows = await self._fetch_geo_device(client, day)

        acquisition_count = await self._repository.replace_acquisition(day, acquisition_rows)
        geo_count = await self._repository.replace_geo_device(day, geo_rows)

        return Ga4IngestResult(day=day, acquisition_rows=acquisition_count, geo_rows=geo_count)

    def _ensure_configured(self) -> None:
        missing: list[str] = []
        for name, value in (("GA4_PROPERTY_ID", settings.ga4_property_id),):
            if _is_placeholder(value):
                missing.append(name)
        if missing:
            raise RuntimeError("GA4 ingest not configured. Set: " + ", ".join(missing))

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http_client is not None:
            yield self._http_client
            return
        async with async_http_client(timeout=20.0) as client:
            yield client

    async def _fetch_acquisition(
        self, client: httpx.AsyncClient, day: dt.date
    ) -> list[GaAcquisitionRow]:
        response = await _run_report(
            client,
            day,
            dimensions=["sessionSource", "sessionMedium", "sessionCampaignName"],
            metrics=[
                "sessions",
                "activeUsers",
                "newUsers",
                "engagedSessions",
                "averageSessionDuration",
            ],
        )
        rows = _parse_ga_rows(response)
        results: list[GaAcquisitionRow] = []
        for row in rows:
            results.append(
                GaAcquisitionRow(
                    day=day,
                    source=str(row.get("sessionSource") or "(direct)"),
                    medium=str(row.get("sessionMedium") or "(none)"),
                    campaign=str(row.get("sessionCampaignName") or "(not set)"),
                    sessions=_parse_int(row.get("sessions")),
                    active_users=_parse_int(row.get("activeUsers")),
                    new_users=_parse_int(row.get("newUsers")),
                    engaged_sessions=_parse_int(row.get("engagedSessions")),
                    avg_session_duration=_parse_float(row.get("averageSessionDuration")),
                )
            )
        return results

    async def _fetch_geo_device(
        self, client: httpx.AsyncClient, day: dt.date
    ) -> list[GaGeoDeviceRow]:
        response = await _run_report(
            client,
            day,
            dimensions=["country", "region", "deviceCategory"],
            metrics=["sessions", "activeUsers"],
        )
        rows = _parse_ga_rows(response)
        results: list[GaGeoDeviceRow] = []
        for row in rows:
            results.append(
                GaGeoDeviceRow(
                    day=day,
                    country=str(row.get("country") or "Unknown"),
                    region=str(row.get("region") or "Unknown"),
                    device_category=str(row.get("deviceCategory") or "unknown"),
                    sessions=_parse_int(row.get("sessions")),
                    active_users=_parse_int(row.get("activeUsers")),
                )
            )
        return results


def _ga_url() -> str:
    base = settings.ga4_api_base_url.rstrip("/")
    return f"{base}/properties/{settings.ga4_property_id}:runReport"


async def _auth_headers() -> dict[str, str]:
    token = settings.ga4_access_token
    if _is_placeholder(token):
        token = await get_access_token(["https://www.googleapis.com/auth/analytics.readonly"])
    return build_auth_headers(token or "", _quota_project())


def _date_range(day: dt.date) -> dict[str, str]:
    day_str = day.isoformat()
    return {"startDate": day_str, "endDate": day_str}


def _is_placeholder(value: str | None) -> bool:
    if not value:
        return True
    return "placeholder" in value.lower()


def _parse_ga_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    dimension_headers = payload.get("dimensionHeaders", [])
    metric_headers = payload.get("metricHeaders", [])
    rows = payload.get("rows", [])
    results: list[dict[str, str]] = []
    for row in rows:
        record: dict[str, str] = {}
        dim_values = row.get("dimensionValues", [])
        for idx, header in enumerate(dimension_headers):
            name = header.get("name")
            if not name:
                continue
            value = dim_values[idx].get("value") if idx < len(dim_values) else ""
            record[name] = value
        metric_values = row.get("metricValues", [])
        for idx, header in enumerate(metric_headers):
            name = header.get("name")
            if not name:
                continue
            value = metric_values[idx].get("value") if idx < len(metric_values) else "0"
            record[name] = value
        results.append(record)
    return results


def _parse_int(value: Any) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def _parse_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


async def _run_report(
    client: httpx.AsyncClient,
    day: dt.date,
    *,
    dimensions: list[str],
    metrics: list[str],
) -> dict[str, Any]:
    url = _ga_url()
    headers = await _auth_headers()
    payload = {
        "dateRanges": [_date_range(day)],
        "dimensions": [{"name": name} for name in dimensions],
        "metrics": [{"name": name} for name in metrics],
        "limit": 10000,
    }
    try:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "GA4 report request", {"url": url})
    return response.json()


def _quota_project() -> str | None:
    project_id = settings.gcp_project_id_raw or settings.gcp_billing_project_id
    if _is_placeholder(project_id):
        return None
    return project_id
