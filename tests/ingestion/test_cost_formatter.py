"""Tests for ingestion cost summary formatter."""

from __future__ import annotations

from typing import Any

from local_pulse.ingestion.core.cost_formatter import MODEL_COL_WIDTH, CostSummaryFormatter


def _metric_row(
    *,
    provider: str | None,
    model: str | None,
    tokens_input: int,
    tokens_output: int,
    cost_usd: float,
) -> dict[str, Any]:
    return {
        "provider": provider,
        "model": model,
        "tokens_input": tokens_input,
        "tokens_output": tokens_output,
        "cost_usd": cost_usd,
    }


def test_format_returns_empty_lines_for_empty_rows() -> None:
    formatter = CostSummaryFormatter()

    assert formatter.format([]) == []


def test_format_aggregates_model_and_provider_dimensions() -> None:
    formatter = CostSummaryFormatter()
    rows = [
        _metric_row(
            provider="openrouter",
            model="openrouter/gpt-4o",
            tokens_input=100,
            tokens_output=50,
            cost_usd=0.12,
        ),
        _metric_row(
            provider="openrouter",
            model="openrouter/gpt-4o",
            tokens_input=200,
            tokens_output=75,
            cost_usd=0.30,
        ),
        _metric_row(
            provider="google_places",
            model=None,
            tokens_input=0,
            tokens_output=0,
            cost_usd=0.01,
        ),
    ]

    lines = formatter.format(rows)
    output = "\n".join(lines)

    assert "MODEL BREAKDOWN (LLM Calls)" in output
    assert "PROVIDER SUMMARY" in output
    assert "openrouter" in output
    assert "google_places" in output
    assert "w/o free: $0.0100" in output
    assert "TOTAL: 3 calls" in output
    assert "$0.420000" in output
    assert "(without free tier: $0.430000)" in output


def test_format_uses_free_tier_label_when_provider_cost_is_zero() -> None:
    formatter = CostSummaryFormatter()
    rows = [
        _metric_row(
            provider="google_places",
            model=None,
            tokens_input=0,
            tokens_output=0,
            cost_usd=0.0,
        )
    ]

    output = "\n".join(formatter.format(rows))

    assert "$0.00*  (free tier)" in output


def test_format_truncates_long_model_name() -> None:
    formatter = CostSummaryFormatter()
    long_model_name = "provider/" + ("x" * 50)
    rows = [
        _metric_row(
            provider="openrouter",
            model=long_model_name,
            tokens_input=1,
            tokens_output=2,
            cost_usd=0.12,
        )
    ]

    output = "\n".join(formatter.format(rows))
    truncated_name = long_model_name[-MODEL_COL_WIDTH:]

    assert truncated_name in output
    assert long_model_name not in output
