"""Orchestrates external ingestion jobs for analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from dataclasses import dataclass

import asyncpg

from apps.admin_platform.analytics_platform.repositories.finops_repository import FinOpsRepository
from apps.admin_platform.analytics_platform.repositories.ga_repository import GaRepository
from apps.admin_platform.analytics_platform.repositories.sentry_repository import SentryRepository
from apps.admin_platform.analytics_platform.services.finops_ingest_service import (
    FinOpsIngestResult,
    FinOpsIngestService,
)
from apps.admin_platform.analytics_platform.services.ga4_ingest_service import (
    Ga4IngestResult,
    Ga4IngestService,
)
from apps.admin_platform.analytics_platform.services.sentry_ingest_service import (
    SentryIngestResult,
    SentryIngestService,
)


@dataclass(frozen=True)
class ExternalIngestResult:
    day: dt.date
    sentry_project_rows: int
    sentry_issue_rows: int
    gcp_cost_rows: int
    openrouter_usage_rows: int
    finance_cost_rows: int
    ga_acquisition_rows: int
    ga_geo_rows: int


class ExternalIngestService:
    """Runs external ingestion jobs in parallel."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        *,
        sentry_service: SentryIngestService | None = None,
        finops_service: FinOpsIngestService | None = None,
        ga_service: Ga4IngestService | None = None,
    ) -> None:
        self._sentry_service = sentry_service or SentryIngestService(SentryRepository(pool))
        self._finops_service = finops_service or FinOpsIngestService(FinOpsRepository(pool))
        self._ga_service = ga_service or Ga4IngestService(GaRepository(pool))

    async def run_external_ingests(self, day: dt.date | None = None) -> ExternalIngestResult:
        target_day = day or _date_days_ago(1)
        finops_task = (
            self._safe_finops_backfill() if day is None else self._safe_finops_ingest(target_day)
        )
        sentry_result, finops_result, ga_result = await asyncio.gather(
            self._safe_sentry_ingest(target_day),
            finops_task,
            self._safe_ga_ingest(target_day),
        )
        return ExternalIngestResult(
            day=finops_result.day if day is None else target_day,
            sentry_project_rows=sentry_result.project_rows,
            sentry_issue_rows=sentry_result.issue_rows,
            gcp_cost_rows=finops_result.gcp_cost_rows,
            openrouter_usage_rows=finops_result.openrouter_usage_rows,
            finance_cost_rows=finops_result.finance_cost_rows,
            ga_acquisition_rows=ga_result.acquisition_rows,
            ga_geo_rows=ga_result.geo_rows,
        )

    async def _safe_sentry_ingest(self, day: dt.date) -> SentryIngestResult:
        try:
            return await self._sentry_service.run_daily_ingest(day)
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("sentry", exc)
            return SentryIngestResult(day=day, project_rows=0, issue_rows=0)

    async def _safe_finops_ingest(self, day: dt.date) -> FinOpsIngestResult:
        try:
            return await self._finops_service.run_daily_ingest(day)
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("finops", exc)
            return FinOpsIngestResult(
                day=day,
                gcp_cost_rows=0,
                openrouter_usage_rows=0,
                finance_cost_rows=0,
            )

    async def _safe_finops_backfill(self) -> FinOpsIngestResult:
        try:
            return await self._finops_service.run_smart_backfill()
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("finops", exc)
            fallback_day = _date_days_ago(1)
            return FinOpsIngestResult(
                day=fallback_day,
                gcp_cost_rows=0,
                openrouter_usage_rows=0,
                finance_cost_rows=0,
            )

    async def _safe_ga_ingest(self, day: dt.date) -> Ga4IngestResult:
        try:
            return await self._ga_service.run_daily_ingest(day)
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("ga4", exc)
            return Ga4IngestResult(day=day, acquisition_rows=0, geo_rows=0)


def _date_days_ago(days: int) -> dt.date:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).date()


logger = logging.getLogger(__name__)


def _log_external_ingest_failure(service: str, exc: Exception) -> None:
    logger.warning("External ingest failed for %s: %s", service, exc)
