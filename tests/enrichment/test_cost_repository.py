"""Regression tests for cost repository persistence helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from apps.pipeline.metrics.cost_calculator_core import APICall, APIProvider
from apps.pipeline.metrics.cost_repository import CostRepository


class _TelemetryWriterStub:
    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    async def write(
        self,
        *,
        conn: object,
        call: APICall,
        provider: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> None:
        _ = conn
        _ = call
        self.calls.append(
            {
                "provider": provider,
                "poster_id": poster_id,
                "run_id": run_id,
                "stage": stage,
            }
        )


@pytest.mark.asyncio
async def test_save_api_calls_records_openrouter_telemetry_only() -> None:
    writer = _TelemetryWriterStub()
    repository = CostRepository(telemetry_writer=writer)
    conn = AsyncMock()
    timestamp = datetime.now(timezone.utc)

    calls = [
        APICall(
            provider=APIProvider.OPENROUTER,
            timestamp=timestamp,
            cost=0.1,
            metadata={},
        ),
        APICall(
            provider=APIProvider.GOOGLE_PLACES,
            timestamp=timestamp,
            cost=0.2,
            metadata={},
        ),
    ]

    await repository.save_api_calls(
        calls=calls,
        poster_id="poster-1",
        run_id="run-1",
        stage="pre_enrichment",
        conn=conn,
    )

    assert len(writer.calls) == 1
    assert writer.calls[0]["provider"] == "openrouter"


@pytest.mark.asyncio
async def test_update_poster_costs_handles_missing_totals_keys() -> None:
    repository = CostRepository()
    conn = AsyncMock()

    await repository.update_poster_costs(
        poster_id="poster-1",
        run_id="run-1",
        totals={"total_cost": 0.0},
        conn=conn,
    )

    assert conn.execute.await_count == 1
