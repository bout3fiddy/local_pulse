"""GA4 ingestion service for acquisition rollups."""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from local_pulse.admin_platform.analytics_platform.repositories.ga_repository import (
    GaAcquisitionRow,
    GaGeoDeviceRow,
    GaRepository,
)
from local_pulse.shared.gcp_auth import build_auth_headers, get_access_token
from local_pulse.shared.http_client import async_http_client, handle_http_error
from local_pulse.shared.settings import settings


@dataclass(frozen=True)
class Ga4IngestResult:
    day: dt.date
    acquisition_rows: int
    geo_rows: int


@dataclass(frozen=True)
class GaNormalizedRow:
    """Normalized GA4 row values aligned to parsed headers."""

    dimension_values: list[str]
    metric_values: list[str]

    def as_record(
        self, *, dimension_headers: list[str], metric_headers: list[str]
    ) -> dict[str, str]:
        record: dict[str, str] = {}
        for index, name in enumerate(dimension_headers):
            record[name] = self.dimension_values[index]
        for index, name in enumerate(metric_headers):
            record[name] = self.metric_values[index]
        return record


class Ga4PayloadSchemaError(RuntimeError):
    """Raised when GA4 response payload shape does not match expected schema."""


@dataclass(frozen=True)
class GaMetricFieldSpec:
    source: str
    target: str
    value_type: Literal["int", "float"]


GA_ACQUISITION_DIMENSION_FIELDS: tuple[tuple[str, str], ...] = (
    ("sessionSource", "source"),
    ("sessionMedium", "medium"),
    ("sessionCampaignName", "campaign"),
)

GA_GEO_DIMENSION_FIELDS: tuple[tuple[str, str], ...] = (
    ("country", "country"),
    ("region", "region"),
    ("deviceCategory", "device_category"),
)

GA_ACQUISITION_METRIC_FIELDS: tuple[GaMetricFieldSpec, ...] = (
    GaMetricFieldSpec(source="sessions", target="sessions", value_type="int"),
    GaMetricFieldSpec(source="activeUsers", target="active_users", value_type="int"),
    GaMetricFieldSpec(source="newUsers", target="new_users", value_type="int"),
    GaMetricFieldSpec(source="engagedSessions", target="engaged_sessions", value_type="int"),
    GaMetricFieldSpec(
        source="averageSessionDuration",
        target="avg_session_duration",
        value_type="float",
    ),
)

GA_GEO_METRIC_FIELDS: tuple[GaMetricFieldSpec, ...] = (
    GaMetricFieldSpec(source="sessions", target="sessions", value_type="int"),
    GaMetricFieldSpec(source="activeUsers", target="active_users", value_type="int"),
)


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
        rows = _parse_ga_rows(
            response,
            expected_dimensions=["sessionSource", "sessionMedium", "sessionCampaignName"],
            expected_metrics=[
                "sessions",
                "activeUsers",
                "newUsers",
                "engagedSessions",
                "averageSessionDuration",
            ],
            report_name="acquisition",
        )
        return [_build_ga_acquisition_row(day, row) for row in rows]

    async def _fetch_geo_device(
        self, client: httpx.AsyncClient, day: dt.date
    ) -> list[GaGeoDeviceRow]:
        response = await _run_report(
            client,
            day,
            dimensions=["country", "region", "deviceCategory"],
            metrics=["sessions", "activeUsers"],
        )
        rows = _parse_ga_rows(
            response,
            expected_dimensions=["country", "region", "deviceCategory"],
            expected_metrics=["sessions", "activeUsers"],
            report_name="geo_device",
        )
        return [_build_ga_geo_device_row(day, row) for row in rows]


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


def _parse_ga_rows(
    payload: dict[str, Any],
    *,
    expected_dimensions: list[str],
    expected_metrics: list[str],
    report_name: str,
) -> list[dict[str, str]]:
    rows = payload.get("rows")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise Ga4PayloadSchemaError(f"GA4 {report_name} rows must be a list.")
    if not rows:
        return []

    dimension_headers = _parse_ga_headers(payload.get("dimensionHeaders"), "dimension", report_name)
    metric_headers = _parse_ga_headers(payload.get("metricHeaders"), "metric", report_name)
    _validate_expected_headers(
        headers=dimension_headers,
        expected=expected_dimensions,
        header_type="dimension",
        report_name=report_name,
    )
    _validate_expected_headers(
        headers=metric_headers,
        expected=expected_metrics,
        header_type="metric",
        report_name=report_name,
    )

    results: list[dict[str, str]] = []
    for row_index, row in enumerate(rows):
        normalized_row = _normalize_ga_row(
            row,
            row_index=row_index,
            report_name=report_name,
            dimension_count=len(dimension_headers),
            metric_count=len(metric_headers),
        )
        results.append(
            normalized_row.as_record(
                dimension_headers=dimension_headers,
                metric_headers=metric_headers,
            )
        )
    return results


def _normalize_ga_row(
    row: Any,
    *,
    row_index: int,
    report_name: str,
    dimension_count: int,
    metric_count: int,
) -> GaNormalizedRow:
    if not isinstance(row, dict):
        raise Ga4PayloadSchemaError(
            f"GA4 {report_name} row {row_index} has invalid row type: {type(row).__name__}."
        )
    dimension_values = _parse_ga_values(
        row.get("dimensionValues"),
        expected_count=dimension_count,
        header_type="dimension",
        report_name=report_name,
        row_index=row_index,
    )
    metric_values = _parse_ga_values(
        row.get("metricValues"),
        expected_count=metric_count,
        header_type="metric",
        report_name=report_name,
        row_index=row_index,
    )
    return GaNormalizedRow(dimension_values=dimension_values, metric_values=metric_values)


def _parse_int(value: Any, *, field_name: str) -> int:
    if value is None or value == "":
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        raise Ga4PayloadSchemaError(f"Invalid numeric value for {field_name}: {value!r}") from None


def _parse_float(value: Any, *, field_name: str) -> float:
    if value is None or value == "":
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        raise Ga4PayloadSchemaError(f"Invalid numeric value for {field_name}: {value!r}") from None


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


def _parse_ga_headers(headers: Any, header_type: str, report_name: str) -> list[str]:
    if not isinstance(headers, list):
        raise Ga4PayloadSchemaError(f"GA4 {report_name} {header_type} headers must be a list.")
    parsed_headers: list[str] = []
    for index, header in enumerate(headers):
        if not isinstance(header, dict):
            raise Ga4PayloadSchemaError(
                f"GA4 {report_name} {header_type} header {index} must be an object."
            )
        name = header.get("name")
        if not isinstance(name, str) or not name:
            raise Ga4PayloadSchemaError(
                f"GA4 {report_name} {header_type} header {index} is missing a valid name."
            )
        parsed_headers.append(name)
    return parsed_headers


def _validate_expected_headers(
    *,
    headers: list[str],
    expected: list[str],
    header_type: str,
    report_name: str,
) -> None:
    missing = [name for name in expected if name not in headers]
    if missing:
        raise Ga4PayloadSchemaError(
            f"GA4 {report_name} missing required {header_type} headers: {', '.join(missing)}"
        )
    if headers[: len(expected)] != expected:
        raise Ga4PayloadSchemaError(
            f"GA4 {report_name} {header_type} header order mismatch: "
            f"expected {expected}, got {headers[: len(expected)]}"
        )


def _parse_ga_values(
    values: Any,
    *,
    expected_count: int,
    header_type: str,
    report_name: str,
    row_index: int,
) -> list[str]:
    if not isinstance(values, list):
        raise Ga4PayloadSchemaError(
            f"GA4 {report_name} row {row_index} {header_type} values must be a list."
        )
    if len(values) < expected_count:
        raise Ga4PayloadSchemaError(
            f"GA4 {report_name} row {row_index} has {len(values)} {header_type} values,"
            f" expected {expected_count}."
        )

    parsed: list[str] = []
    for index in range(expected_count):
        value_entry = values[index]
        if not isinstance(value_entry, dict):
            raise Ga4PayloadSchemaError(
                f"GA4 {report_name} row {row_index} {header_type} value {index} must be an object."
            )
        value = value_entry.get("value")
        if not isinstance(value, str):
            raise Ga4PayloadSchemaError(
                f"GA4 {report_name} row {row_index} {header_type} value {index} must be a string."
            )
        parsed.append(value)
    return parsed


def _parse_dimension_fields(
    row: dict[str, str],
    *,
    mappings: tuple[tuple[str, str], ...],
) -> dict[str, str]:
    return {target: str(row[source]) for source, target in mappings}


def _parse_metric_fields(
    row: dict[str, str],
    *,
    specs: tuple[GaMetricFieldSpec, ...],
) -> dict[str, int | float]:
    parsed: dict[str, int | float] = {}
    for spec in specs:
        value = row[spec.source]
        if spec.value_type == "int":
            parsed[spec.target] = _parse_int(value, field_name=spec.source)
        else:
            parsed[spec.target] = _parse_float(value, field_name=spec.source)
    return parsed


def _build_ga_acquisition_row(day: dt.date, row: dict[str, str]) -> GaAcquisitionRow:
    dimensions = _parse_dimension_fields(row, mappings=GA_ACQUISITION_DIMENSION_FIELDS)
    metrics = _parse_metric_fields(row, specs=GA_ACQUISITION_METRIC_FIELDS)
    return GaAcquisitionRow(day=day, **dimensions, **metrics)


def _build_ga_geo_device_row(day: dt.date, row: dict[str, str]) -> GaGeoDeviceRow:
    dimensions = _parse_dimension_fields(row, mappings=GA_GEO_DIMENSION_FIELDS)
    metrics = _parse_metric_fields(row, specs=GA_GEO_METRIC_FIELDS)
    return GaGeoDeviceRow(day=day, **dimensions, **metrics)
