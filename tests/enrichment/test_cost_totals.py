"""Tests for shared cost totals aggregation primitives."""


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
    assert totals.costs_by_provider["openrouter"] == pytest.approx(0.3)
    assert totals.costs_by_provider["google_places"] == pytest.approx(0.3)
    assert totals.calls_by_provider["openrouter"] == 2
    assert totals.calls_by_provider["google_places"] == 1
    assert totals.tokens_input_total == 30
    assert totals.tokens_output_total == 15
    assert totals.queries_total == 2
