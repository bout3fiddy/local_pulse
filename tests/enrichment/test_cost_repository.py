"""Regression tests for cost repository persistence helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from local_pulse.pipeline.metrics.cost_calculator_core import APICall, APIProvider
from local_pulse.pipeline.metrics.cost_repository import CostRepository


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


@pytest.mark.asyncio
async def test_update_poster_costs_uses_provider_spec_columns_and_other_bucket() -> None:
    repository = CostRepository()
    conn = AsyncMock()

    await repository.update_poster_costs(
        poster_id="poster-1",
        run_id="run-1",
        totals={
            "total_cost": 3.0,
            "total_calls": 7,
            "costs_by_provider": {
                "openrouter": 1.0,
                "google_places": 0.5,
                "firecrawl": 0.25,
                "spotify": 0.25,
                "exa": 1.0,
            },
            "calls_by_provider": {
                "openrouter": 2,
                "google_places": 1,
                "firecrawl": 1,
                "spotify": 1,
                "exa": 2,
            },
            "tokens_input_total": 12,
            "tokens_output_total": 5,
        },
        conn=conn,
    )

    assert conn.execute.await_count == 1
    execute_args = conn.execute.await_args.args
    query = execute_args[0]
    values = execute_args[1:]

    assert "llm_cost_usd" in query
    assert "spotify_calls_count" in query
    assert values == (
        "poster-1",
        3.0,
        1.0,  # llm_cost_usd (openrouter)
        0.0,  # cse_cost_usd (google_cse)
        0.5,  # places_cost_usd
        0.25,  # firecrawl_cost_usd
        0.25,  # spotify_cost_usd
        1.0,  # other_costs_usd (exa)
        12,
        5,
        2,  # llm_calls_count
        0,  # cse_calls_count
        1,  # places_calls_count
        1,  # firecrawl_calls_count
        1,  # spotify_calls_count
        2,  # other_calls_count
        "run-1",
    )
