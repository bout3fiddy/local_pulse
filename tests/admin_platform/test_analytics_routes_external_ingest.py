"""Tests for analytics external ingest route serialization."""

from __future__ import annotations

import datetime as dt
import os
from types import MappingProxyType

import pytest

os.environ.setdefault(
    "SUPABASE_DATABASE_URL",
    "postgresql://test-user:test-pass@localhost:5432/test",
)

from local_pulse.admin_platform.api.analytics_routes import trigger_external_ingest
from local_pulse.admin_platform.analytics_platform.services.external_ingest_service import (
    ExternalIngestResult,
)


class _ExternalIngestStub:
    async def run_external_ingests(self, day: dt.date | None = None) -> ExternalIngestResult:
        assert day == dt.date(2026, 1, 18)
        return ExternalIngestResult(
            day=day,
            sentry_project_rows=1,
            sentry_issue_rows=2,
            gcp_cost_rows=3,
            openrouter_usage_rows=4,
            finance_cost_rows=5,
            ga_acquisition_rows=6,
            ga_geo_rows=7,
            degraded=True,
            degraded_services=("finops",),
            degraded_reasons=MappingProxyType({"finops": "partial_refresh_window"}),
        )


@pytest.mark.asyncio
async def test_trigger_external_ingest_serializes_mappingproxy_result() -> None:
    response = await trigger_external_ingest(
        day=dt.date(2026, 1, 18),
        _user={"email": "admin@example.com"},
        ingest_service=_ExternalIngestStub(),
    )

    assert response.status == "success"
    assert response.day == "2026-01-18"
    assert response.result is not None
    assert response.result["day"] == "2026-01-18"
    assert response.result["degraded_services"] == ["finops"]
    assert response.result["degraded_reasons"] == {"finops": "partial_refresh_window"}
