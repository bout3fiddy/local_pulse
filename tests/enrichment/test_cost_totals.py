"""Tests for shared cost totals aggregation primitives."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from local_pulse.pipeline.metrics.cost_calculator_core import APICall, APIProvider
from local_pulse.pipeline.metrics.cost_totals import CostTotals


def _call(
    *,
    provider: APIProvider,
    cost: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    queries: int = 0,
) -> APICall:
    return APICall(
        provider=provider,
        timestamp=datetime.now(timezone.utc),
        cost=cost,
        metadata={
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "queries": queries,
        },
    )


def test_from_calls_aggregates_provider_costs_and_tokens() -> None:
    totals = CostTotals.from_calls(
        [
            _call(provider=APIProvider.OPENROUTER, cost=0.1, input_tokens=10, output_tokens=5),
            _call(provider=APIProvider.OPENROUTER, cost=0.2, input_tokens=20, output_tokens=10),
            _call(provider=APIProvider.GOOGLE_PLACES, cost=0.3, queries=2),
        ]
    )

    assert totals.total_calls == 3
    assert totals.total_cost == pytest.approx(0.6)
    assert totals.provider_cost("openrouter") == pytest.approx(0.3)
    assert totals.provider_cost("google_places") == pytest.approx(0.3)
    assert totals.provider_calls("openrouter") == 2
    assert totals.provider_calls("google_places") == 1
    assert totals.tokens_input_total == 30
    assert totals.tokens_output_total == 15
    assert totals.queries_total == 2


def test_from_mapping_coerces_values_and_falls_back_to_provider_sums() -> None:
    totals = CostTotals.from_mapping(
        {
            "costs_by_provider": {"openrouter": "0.3", "google_places": 0.7},
            "calls_by_provider": {"openrouter": "2", "google_places": 1},
            "tokens_input_total": "9",
            "tokens_output_total": 4,
            "queries_total": "3",
        }
    )

    assert totals.total_cost == pytest.approx(1.0)
    assert totals.total_calls == 3
    assert totals.tokens_input_total == 9
    assert totals.tokens_output_total == 4
    assert totals.queries_total == 3


def test_other_cost_and_calls_use_known_provider_set() -> None:
    totals = CostTotals.from_mapping(
        {
            "total_cost": 2.0,
            "total_calls": 8,
            "costs_by_provider": {"openrouter": 1.0, "google_places": 0.5},
            "calls_by_provider": {"openrouter": 4, "google_places": 2},
        }
    )

    known = {"openrouter", "google_places"}
    assert totals.other_cost(known) == pytest.approx(0.5)
    assert totals.other_calls(known) == 2
