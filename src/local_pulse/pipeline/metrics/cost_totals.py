"""Shared cost totals aggregation primitives."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from local_pulse.pipeline.metrics.cost_calculator_core import APICall


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass(slots=True)
class CostTotals:
    """Typed totals structure shared by cost tracker and repository layers."""

    total_cost: float = 0.0
    total_calls: int = 0
    costs_by_provider: dict[str, float] = field(default_factory=dict)
    calls_by_provider: dict[str, int] = field(default_factory=dict)
    tokens_input_total: int = 0
    tokens_output_total: int = 0
    queries_total: int = 0

    @classmethod
    def from_calls(cls, calls: Sequence[APICall]) -> CostTotals:
        totals = cls()
        for call in calls:
            provider_key = call.provider.value
            call_cost = float(call.cost)
            metadata = call.metadata if isinstance(call.metadata, Mapping) else {}

            totals.total_cost += call_cost
            totals.total_calls += 1
            totals.costs_by_provider[provider_key] = (
                totals.costs_by_provider.get(provider_key, 0.0) + call_cost
            )
            totals.calls_by_provider[provider_key] = (
                totals.calls_by_provider.get(provider_key, 0) + 1
            )
            totals.tokens_input_total += _coerce_int(metadata.get("input_tokens", 0))
            totals.tokens_output_total += _coerce_int(metadata.get("output_tokens", 0))
            totals.queries_total += _coerce_int(metadata.get("queries", 0))

        return totals

    def as_dict(self) -> dict[str, Any]:
        return {
            "total_cost": self.total_cost,
            "total_calls": self.total_calls,
            "costs_by_provider": dict(self.costs_by_provider),
            "calls_by_provider": dict(self.calls_by_provider),
            "tokens_input_total": self.tokens_input_total,
            "tokens_output_total": self.tokens_output_total,
            "queries_total": self.queries_total,
        }
