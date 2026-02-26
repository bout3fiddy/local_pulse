"""Tests for external ingest orchestrator."""

from __future__ import annotations

import datetime as dt
from unittest.mock import MagicMock

import pytest

from local_pulse.admin_platform.analytics_platform.services.external_ingest_service import (
    ExternalIngestService,
)
from local_pulse.admin_platform.analytics_platform.services.finops_ingest_service import FinOpsIngestResult
from local_pulse.admin_platform.analytics_platform.services.ga4_ingest_service import Ga4IngestResult
from local_pulse.admin_platform.analytics_platform.services.sentry_ingest_service import SentryIngestResult


class _SentryStub:
    async def run_daily_ingest(self, day: dt.date) -> SentryIngestResult:
        return SentryIngestResult(day=day, project_rows=2, issue_rows=3)


class _FinOpsStub:
    async def run_daily_ingest(self, day: dt.date) -> FinOpsIngestResult:
        return FinOpsIngestResult(
            day=day,
            gcp_cost_rows=4,
            openrouter_usage_rows=5,
            finance_cost_rows=6,
        )


class _FinOpsDegradedStub:
    async def run_daily_ingest(self, day: dt.date) -> FinOpsIngestResult:
        return FinOpsIngestResult(
            day=day,
            gcp_cost_rows=4,
            openrouter_usage_rows=5,
            finance_cost_rows=6,
            degraded_reason="partial_refresh_window",
        )


class _FinOpsBackfillStub:
    async def run_daily_ingest(self, day: dt.date) -> FinOpsIngestResult:
        raise AssertionError("run_daily_ingest should not be called for smart backfill")

    async def run_smart_backfill(
        self, *, allow_partial_refresh: bool = True
    ) -> FinOpsIngestResult:
        assert allow_partial_refresh is True
        return FinOpsIngestResult(
            day=dt.date(2025, 12, 17),
            gcp_cost_rows=9,
            openrouter_usage_rows=8,
            finance_cost_rows=7,
        )


class _GaStub:
    async def run_daily_ingest(self, day: dt.date) -> Ga4IngestResult:
        return Ga4IngestResult(day=day, acquisition_rows=7, geo_rows=8)


class _FailingGaStub:
    async def run_daily_ingest(self, day: dt.date) -> Ga4IngestResult:
        raise RuntimeError("GA4 down")


class _FailingFinOpsBackfillStub:
    async def run_daily_ingest(self, day: dt.date) -> FinOpsIngestResult:
        raise AssertionError("run_daily_ingest should not be called for smart backfill")

    async def run_smart_backfill(
        self, *, allow_partial_refresh: bool = True
    ) -> FinOpsIngestResult:
        assert allow_partial_refresh is True
        raise RuntimeError("backfill down")


@pytest.mark.asyncio
async def test_external_ingest_aggregates_results() -> None:
    day = dt.date(2026, 1, 18)
    service = ExternalIngestService(
        MagicMock(),
        sentry_service=_SentryStub(),
        finops_service=_FinOpsStub(),
        ga_service=_GaStub(),
    )

    result = await service.run_external_ingests(day)

    assert result.day == day
    assert result.sentry_project_rows == 2
    assert result.sentry_issue_rows == 3
    assert result.gcp_cost_rows == 4
    assert result.openrouter_usage_rows == 5
    assert result.finance_cost_rows == 6
    assert result.ga_acquisition_rows == 7
    assert result.ga_geo_rows == 8


@pytest.mark.asyncio
async def test_external_ingest_handles_partial_failures() -> None:
    day = dt.date(2026, 1, 18)
    service = ExternalIngestService(
        MagicMock(),
        sentry_service=_SentryStub(),
        finops_service=_FinOpsStub(),
        ga_service=_FailingGaStub(),
    )

    result = await service.run_external_ingests(day)

    assert result.day == day
    assert result.sentry_project_rows == 2
    assert result.sentry_issue_rows == 3
    assert result.gcp_cost_rows == 4
    assert result.openrouter_usage_rows == 5
    assert result.finance_cost_rows == 6
    assert result.ga_acquisition_rows == 0
    assert result.ga_geo_rows == 0


@pytest.mark.asyncio
async def test_external_ingest_smart_backfill_when_day_none() -> None:
    service = ExternalIngestService(
        MagicMock(),
        sentry_service=_SentryStub(),
        finops_service=_FinOpsBackfillStub(),
        ga_service=_GaStub(),
    )

    result = await service.run_external_ingests(None)

    assert result.day == dt.date(2025, 12, 17)
    assert result.gcp_cost_rows == 9
    assert result.openrouter_usage_rows == 8
    assert result.finance_cost_rows == 7


@pytest.mark.asyncio
async def test_external_ingest_uses_finops_result_degraded_reason_when_present() -> None:
    day = dt.date(2026, 1, 18)
    service = ExternalIngestService(
        MagicMock(),
        sentry_service=_SentryStub(),
        finops_service=_FinOpsDegradedStub(),
        ga_service=_GaStub(),
    )

    result = await service.run_external_ingests(day)

    assert result.degraded is True
    assert result.degraded_services == ("finops",)
    assert result.degraded_reasons == {"finops": "partial_refresh_window"}

    with pytest.raises(AttributeError):
        result.degraded_services.append("ga4")

    with pytest.raises(TypeError):
        result.degraded_reasons["ga4"] = "down"


@pytest.mark.asyncio
async def test_external_ingest_backfill_failure_uses_fallback_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fallback_day = dt.date(2026, 1, 17)
    monkeypatch.setattr(
        "local_pulse.admin_platform.analytics_platform.services.external_ingest_service.date_days_ago",
        lambda _days: fallback_day,
    )
    service = ExternalIngestService(
        MagicMock(),
        sentry_service=_SentryStub(),
        finops_service=_FailingFinOpsBackfillStub(),
        ga_service=_GaStub(),
    )

    result = await service.run_external_ingests(None)

    assert result.day == fallback_day
    assert result.gcp_cost_rows == 0
    assert result.openrouter_usage_rows == 0
    assert result.finance_cost_rows == 0
    assert result.degraded is True
    assert result.degraded_services == ("finops",)
    assert result.degraded_reasons["finops"] == "RuntimeError: backfill down"
