"""Orchestrates external ingestion jobs for analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import dataclass

import asyncpg

from apps.admin_platform.analytics_platform.repositories.finops_repository import FinOpsRepository
from apps.admin_platform.analytics_platform.repositories.ga_repository import GaRepository
from apps.admin_platform.analytics_platform.repositories.sentry_repository import SentryRepository
from apps.admin_platform.analytics_platform.services.finops_ingest_service import (
    FinOpsIngestService,
)
from apps.admin_platform.analytics_platform.services.ga4_ingest_service import (
    Ga4IngestService,
)
from apps.admin_platform.analytics_platform.services.sentry_ingest_service import (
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
        sentry_result, finops_result, ga_result = await asyncio.gather(
            self._sentry_service.run_daily_ingest(target_day),
            self._finops_service.run_daily_ingest(target_day),
            self._ga_service.run_daily_ingest(target_day),
        )
        return ExternalIngestResult(
            day=target_day,
            sentry_project_rows=sentry_result.project_rows,
            sentry_issue_rows=sentry_result.issue_rows,
            gcp_cost_rows=finops_result.gcp_cost_rows,
            openrouter_usage_rows=finops_result.openrouter_usage_rows,
            finance_cost_rows=finops_result.finance_cost_rows,
            ga_acquisition_rows=ga_result.acquisition_rows,
            ga_geo_rows=ga_result.geo_rows,
        )


def _date_days_ago(days: int) -> dt.date:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).date()
