"""Regression tests for cost repository persistence helpers."""


from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from local_pulse.pipeline.metrics.cost_calculator_core import APICall, APIProvider
from local_pulse.pipeline.metrics.cost_repository import CostRepository


@pytest.mark.asyncio
async def test_save_api_calls_persists_each_call_with_stage_fallback() -> None:
    repository = CostRepository()
    conn = AsyncMock()
    timestamp = datetime.now(timezone.utc)

    calls = [
        APICall(
            provider=APIProvider.OPENROUTER,
            timestamp=timestamp,
            cost=0.1,
            metadata={"model": "openai/gpt-5", "operation": "completion"},
        ),
        APICall(
            provider=APIProvider.GOOGLE_PLACES,
            timestamp=timestamp,
            cost=0.2,
            metadata={"queries": 2},
            stage="enrichment",
        ),
    ]

    await repository.save_api_calls(
        calls=calls,
        poster_id="poster-1",
        run_id="run-1",
        stage="pre_enrichment",
        conn=conn,
    )

    assert conn.execute.await_count == 2
    first_call = conn.execute.await_args_list[0].args
    second_call = conn.execute.await_args_list[1].args

    assert first_call[1:5] == ("poster-1", "run-1", "pre_enrichment", "openrouter")
    assert second_call[1:5] == ("poster-1", "run-1", "enrichment", "google_places")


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
