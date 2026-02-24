"""Orchestrates external ingestion jobs for analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from types import MappingProxyType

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
from apps.admin_platform.analytics_platform.utils.dates import date_days_ago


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
    degraded: bool = False
    degraded_services: tuple[str, ...] = ()
    degraded_reasons: Mapping[str, str] = dataclass_field(
        default_factory=lambda: MappingProxyType({})
    )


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
        target_day = day or date_days_ago(1)
        finops_task = (
            self._safe_finops_backfill() if day is None else self._safe_finops_ingest(target_day)
        )
        sentry_result, finops_result, ga_result = await asyncio.gather(
            self._safe_sentry_ingest(target_day),
            finops_task,
            self._safe_ga_ingest(target_day),
        )
        degraded_reasons: dict[str, str] = {}
        if sentry_result[1]:
            degraded_reasons["sentry"] = sentry_result[1]
        finops_reason = finops_result[1] or finops_result[0].degraded_reason
        if finops_reason:
            degraded_reasons["finops"] = finops_reason
        if ga_result[1]:
            degraded_reasons["ga4"] = ga_result[1]
        degraded_services = tuple(sorted(degraded_reasons))

        return ExternalIngestResult(
            day=finops_result[0].day if day is None else target_day,
            sentry_project_rows=sentry_result[0].project_rows,
            sentry_issue_rows=sentry_result[0].issue_rows,
            gcp_cost_rows=finops_result[0].gcp_cost_rows,
            openrouter_usage_rows=finops_result[0].openrouter_usage_rows,
            finance_cost_rows=finops_result[0].finance_cost_rows,
            ga_acquisition_rows=ga_result[0].acquisition_rows,
            ga_geo_rows=ga_result[0].geo_rows,
            degraded=bool(degraded_services),
            degraded_services=degraded_services,
            degraded_reasons=MappingProxyType(dict(degraded_reasons)),
        )

    async def _safe_sentry_ingest(self, day: dt.date) -> tuple[SentryIngestResult, str | None]:
        try:
            return await self._sentry_service.run_daily_ingest(day), None
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("sentry", exc)
            return (
                SentryIngestResult(day=day, project_rows=0, issue_rows=0),
                _format_failure_reason(exc),
            )

    async def _safe_finops_ingest(self, day: dt.date) -> tuple[FinOpsIngestResult, str | None]:
        try:
            return await self._finops_service.run_daily_ingest(day), None
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("finops", exc)
            return (
                FinOpsIngestResult(
                    day=day,
                    gcp_cost_rows=0,
                    openrouter_usage_rows=0,
                    finance_cost_rows=0,
                    mode="daily_ingest",
                    degraded_reason=_format_failure_reason(exc),
                ),
                _format_failure_reason(exc),
            )

    async def _safe_finops_backfill(self) -> tuple[FinOpsIngestResult, str | None]:
        try:
            result = await self._finops_service.run_smart_backfill(allow_partial_refresh=True)
            return result, result.degraded_reason
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("finops", exc)
            fallback_day = date_days_ago(1)
            reason = _format_failure_reason(exc)
            return (
                FinOpsIngestResult(
                    day=fallback_day,
                    gcp_cost_rows=0,
                    openrouter_usage_rows=0,
                    finance_cost_rows=0,
                    mode="partial_refresh",
                    degraded_reason=reason,
                ),
                reason,
            )

    async def _safe_ga_ingest(self, day: dt.date) -> tuple[Ga4IngestResult, str | None]:
        try:
            return await self._ga_service.run_daily_ingest(day), None
        except Exception as exc:  # noqa: BLE001 - isolate upstream failures
            _log_external_ingest_failure("ga4", exc)
            return (
                Ga4IngestResult(day=day, acquisition_rows=0, geo_rows=0),
                _format_failure_reason(exc),
            )


logger = logging.getLogger(__name__)


def _log_external_ingest_failure(service: str, exc: Exception) -> None:
    logger.warning("External ingest failed for %s: %s", service, exc)


def _format_failure_reason(exc: Exception) -> str:
    return f"{exc.__class__.__name__}: {exc}"
