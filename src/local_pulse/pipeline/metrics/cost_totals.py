"""Shared cost totals aggregation primitives."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from local_pulse.pipeline.metrics.cost_calculator_core import APICall


def _coerce_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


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

    @classmethod
    def from_mapping(cls, raw_totals: Mapping[str, Any] | None) -> CostTotals:
        data = raw_totals or {}
        costs_raw = data.get("costs_by_provider")
        calls_raw = data.get("calls_by_provider")

        costs_by_provider = (
            {str(key): _coerce_float(value) for key, value in costs_raw.items()}
            if isinstance(costs_raw, Mapping)
            else {}
        )
        calls_by_provider = (
            {str(key): _coerce_int(value) for key, value in calls_raw.items()}
            if isinstance(calls_raw, Mapping)
            else {}
        )

        default_total_cost = sum(costs_by_provider.values())
        default_total_calls = sum(calls_by_provider.values())

        return cls(
            total_cost=_coerce_float(data.get("total_cost"), default_total_cost),
            total_calls=_coerce_int(data.get("total_calls"), default_total_calls),
            costs_by_provider=costs_by_provider,
            calls_by_provider=calls_by_provider,
            tokens_input_total=_coerce_int(data.get("tokens_input_total", 0)),
            tokens_output_total=_coerce_int(data.get("tokens_output_total", 0)),
            queries_total=_coerce_int(data.get("queries_total", 0)),
        )

    def provider_cost(self, provider: str) -> float:
        return _coerce_float(self.costs_by_provider.get(provider, 0.0))

    def provider_calls(self, provider: str) -> int:
        return _coerce_int(self.calls_by_provider.get(provider, 0))

    def other_cost(self, known_provider_keys: set[str]) -> float:
        known_cost = sum(self.provider_cost(provider) for provider in known_provider_keys)
        return self.total_cost - known_cost

    def other_calls(self, known_provider_keys: set[str]) -> int:
        known_calls = sum(self.provider_calls(provider) for provider in known_provider_keys)
        return self.total_calls - known_calls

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
