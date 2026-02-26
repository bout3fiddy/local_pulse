"""
Cost Summary Formatter for Ingestion Pipeline.

Formats cost summary data into ASCII table for logging.
Separated from CombinedProcessor to follow SRP - formatting is distinct from processing.
"""

from dataclasses import dataclass
from typing import Literal, TypeAlias

import asyncpg

# Free tier providers (no cost tracking)
FREE_TIER_PROVIDERS = frozenset({"google_places", "spotify"})

# Display width for model names in cost summary table
MODEL_COL_WIDTH = 38

CostAlign: TypeAlias = Literal["left", "right"]


@dataclass
class DimensionSummary:
    """Aggregated metrics for one dimension value (provider/model)."""

    calls: int = 0
    cost: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0

    def add(self, *, tokens_in: int, tokens_out: int, cost: float) -> None:
        self.calls += 1
        self.cost += cost
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out

    def __getitem__(self, key: str) -> int | float:
        # Backward-compat mapping-style access used by existing tests/callers.
        return {
            "calls": self.calls,
            "cost": self.cost,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
        }[key]

    def get(self, key: str, default: int | float | None = None) -> int | float | None:
        try:
            return self[key]
        except KeyError:
            return default


@dataclass
class CostTotals:
    """Aggregated totals across all rows."""

    cost_actual: float = 0.0
    cost_potential: float = 0.0
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def add_row(
        self,
        *,
        provider: str,
        tokens_in: int,
        tokens_out: int,
        cost: float,
        free_tier_providers: frozenset[str],
    ) -> None:
        self.cost_potential += cost
        if provider not in free_tier_providers:
            self.cost_actual += cost
        self.calls += 1
        self.input_tokens += tokens_in
        self.output_tokens += tokens_out

    def __getitem__(self, key: str) -> int | float:
        # Backward-compat mapping-style access used by existing tests/callers.
        return {
            "cost_actual": self.cost_actual,
            "cost_potential": self.cost_potential,
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }[key]

    def get(self, key: str, default: int | float | None = None) -> int | float | None:
        try:
            return self[key]
        except KeyError:
            return default


DimensionStats: TypeAlias = dict[str, DimensionSummary]


class CostSummaryFormatter:
    """
    Formats cost summary data into ASCII table for logging.

    Separated from CombinedProcessor to follow SRP - formatting is distinct from processing.
    """

    def __init__(self, free_tier_providers: frozenset[str] = FREE_TIER_PROVIDERS) -> None:
        self.free_tier_providers = free_tier_providers

    def format(self, rows: list[asyncpg.Record]) -> list[str]:
        """
        Format API call metrics into ASCII table lines.

        @param rows: Database rows from api_call_metrics table
        @return: List of formatted lines ready for logging
        """
        if not rows:
            return []

        provider_stats, model_stats, totals = self._aggregate_stats(rows)
        return self._build_table(provider_stats, model_stats, totals)

    def _aggregate_stats(
        self, rows: list[asyncpg.Record]
    ) -> tuple[DimensionStats, DimensionStats, CostTotals]:
        """Aggregate statistics from raw database rows."""
        provider_stats: DimensionStats = {}
        model_stats: DimensionStats = {}
        totals = CostTotals()

        for row in rows:
            provider = str(row["provider"] or "unknown")
            model = row["model"]
            tokens_in = row["tokens_input"] or 0
            tokens_out = row["tokens_output"] or 0
            cost = float(row["cost_usd"] or 0)

            self._aggregate_dimension(
                provider_stats,
                provider,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost=cost,
            )

            if model:
                self._aggregate_dimension(
                    model_stats,
                    str(model),
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost=cost,
                )

            totals.add_row(
                provider=provider,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost=cost,
                free_tier_providers=self.free_tier_providers,
            )

        return provider_stats, model_stats, totals

    def _aggregate_dimension(
        self,
        stats: DimensionStats,
        dimension_value: str,
        *,
        tokens_in: int,
        tokens_out: int,
        cost: float,
    ) -> None:
        """Update aggregate metrics for a dimension value."""
        bucket = stats.setdefault(dimension_value, DimensionSummary())
        bucket.add(tokens_in=tokens_in, tokens_out=tokens_out, cost=cost)

    def _sorted_dimension_items(self, stats: DimensionStats) -> list[tuple[str, DimensionSummary]]:
        """Sort dimension rows by descending cost."""
        return sorted(stats.items(), key=lambda item: item[1].cost, reverse=True)

    def _format_token_value(self, value: int, *, dash_for_zero: bool) -> str:
        if value <= 0 and dash_for_zero:
            return "-"
        return f"{value:,}"

    def _format_dimension_row(
        self,
        *,
        label: str,
        label_width: int,
        summary: DimensionSummary,
        cost_cell: str,
        cost_width: int,
        cost_align: CostAlign,
        dash_for_zero_tokens: bool,
    ) -> str:
        token_in = self._format_token_value(summary.tokens_in, dash_for_zero=dash_for_zero_tokens)
        token_out = self._format_token_value(summary.tokens_out, dash_for_zero=dash_for_zero_tokens)
        cost_column = (
            f"{cost_cell:>{cost_width}}" if cost_align == "right" else f"{cost_cell:<{cost_width}}"
        )
        return (
            f"║ {label:<{label_width}} │ {summary.calls:>5} │ {token_in:>10} │ "
            f"{token_out:>10} │ {cost_column} ║"
        )

    def _format_provider_cost(self, provider: str, summary: DimensionSummary) -> str:
        if provider in self.free_tier_providers:
            if summary.cost > 0:
                return f"$0.00* (w/o free: ${summary.cost:.4f})"
            return "$0.00*  (free tier)"
        return f"${summary.cost:.6f}"

    def _build_table(
        self,
        provider_stats: DimensionStats,
        model_stats: DimensionStats,
        totals: CostTotals,
    ) -> list[str]:
        """Build the ASCII table."""
        lines = [
            "",
            "╔════════════════════════════════════════════════════════════════════════════════════════════╗",
            "║                              COST SUMMARY                                                  ║",
            "╠════════════════════════════════════════════════════════════════════════════════════════════╣",
        ]

        if model_stats:
            lines.extend(self._format_model_section(model_stats))

        lines.extend(self._format_provider_section(provider_stats))
        lines.extend(self._format_footer(totals))

        return lines

    def _format_model_section(self, model_stats: DimensionStats) -> list[str]:
        """Format the model breakdown section."""
        lines = [
            "║  MODEL BREAKDOWN (LLM Calls)                                                           ║",
            "╠════════════════════════════════════════╤═══════╤════════════╤════════════╤════════════╣",
            "║ Model                                  │ Calls │  Input Tok │ Output Tok │       Cost ║",
            "╠════════════════════════════════════════╪═══════╪════════════╪════════════╪════════════╣",
        ]

        for model, summary in self._sorted_dimension_items(model_stats):
            model_display = model[-MODEL_COL_WIDTH:] if len(model) > MODEL_COL_WIDTH else model
            lines.append(
                self._format_dimension_row(
                    label=model_display,
                    label_width=MODEL_COL_WIDTH,
                    summary=summary,
                    cost_cell=f"${summary.cost:.4f}",
                    cost_width=10,
                    cost_align="right",
                    dash_for_zero_tokens=False,
                )
            )

        lines.append(
            "╠════════════════════════════════════════╧═══════╧════════════╧════════════╧════════════╣"
        )
        return lines

    def _format_provider_section(self, provider_stats: DimensionStats) -> list[str]:
        """Format the provider summary section."""
        lines = [
            "║  PROVIDER SUMMARY                                                                      ║",
            "╠══════════════════════════╤═══════╤════════════╤════════════╤════════════════════════════╣",
            "║ Provider                 │ Calls │  Input Tok │ Output Tok │ Cost                       ║",
            "╠══════════════════════════╪═══════╪════════════╪════════════╪════════════════════════════╣",
        ]

        for provider, summary in self._sorted_dimension_items(provider_stats):
            lines.append(
                self._format_dimension_row(
                    label=provider,
                    label_width=24,
                    summary=summary,
                    cost_cell=self._format_provider_cost(provider, summary),
                    cost_width=26,
                    cost_align="left",
                    dash_for_zero_tokens=True,
                )
            )

        return lines

    def _format_footer(self, totals: CostTotals) -> list[str]:
        """Format the footer with totals."""
        lines = [
            "╠══════════════════════════╧═══════╧════════════╧════════════╧════════════════════════════╣",
        ]

        total_line = (
            f"TOTAL: {totals.calls} calls │ {totals.input_tokens:,} input │ "
            f"{totals.output_tokens:,} output │ ${totals.cost_actual:.6f}"
        )
        lines.append(f"║ {total_line:<88} ║")

        if totals.cost_potential > totals.cost_actual:
            potential_line = f"(without free tier: ${totals.cost_potential:.6f})"
            lines.append(f"║ {potential_line:<88} ║")

        lines.extend(
            [
                "╠════════════════════════════════════════════════════════════════════════════════════════════╣",
                "║ * Free at current volume - would cost more at scale (see 'w/o free' for paid rates)      ║",
                "╚════════════════════════════════════════════════════════════════════════════════════════════╝",
            ]
        )

        return lines
