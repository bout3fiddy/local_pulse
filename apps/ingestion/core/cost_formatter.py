"""
Cost Summary Formatter for Ingestion Pipeline.

Formats cost summary data into ASCII table for logging.
Separated from CombinedProcessor to follow SRP - formatting is distinct from processing.
"""

import asyncpg

# Free tier providers (no cost tracking)
FREE_TIER_PROVIDERS = frozenset({"google_places", "spotify"})

# Display width for model names in cost summary table
MODEL_COL_WIDTH = 38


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
    ) -> tuple[dict[str, dict], dict[str, dict], dict]:
        """Aggregate statistics from raw database rows."""
        provider_stats: dict[str, dict] = {}
        model_stats: dict[str, dict] = {}
        totals = {
            "cost_actual": 0.0,
            "cost_potential": 0.0,
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
        }

        for row in rows:
            provider = row["provider"] or "unknown"
            model = row["model"]
            tokens_in = row["tokens_input"] or 0
            tokens_out = row["tokens_output"] or 0
            cost = float(row["cost_usd"] or 0)

            self._update_provider_stats(provider_stats, provider, tokens_in, tokens_out, cost)

            if model:
                self._update_model_stats(model_stats, model, tokens_in, tokens_out, cost)

            totals["cost_potential"] += cost
            if provider not in self.free_tier_providers:
                totals["cost_actual"] += cost
            totals["calls"] += 1
            totals["input_tokens"] += tokens_in
            totals["output_tokens"] += tokens_out

        return provider_stats, model_stats, totals

    def _update_provider_stats(
        self,
        stats: dict[str, dict],
        provider: str,
        tokens_in: int,
        tokens_out: int,
        cost: float,
    ) -> None:
        """Update provider statistics."""
        if provider not in stats:
            stats[provider] = {"calls": 0, "cost": 0.0, "tokens_in": 0, "tokens_out": 0}
        stats[provider]["calls"] += 1
        stats[provider]["cost"] += cost
        stats[provider]["tokens_in"] += tokens_in
        stats[provider]["tokens_out"] += tokens_out

    def _update_model_stats(
        self,
        stats: dict[str, dict],
        model: str,
        tokens_in: int,
        tokens_out: int,
        cost: float,
    ) -> None:
        """Update model statistics."""
        if model not in stats:
            stats[model] = {"calls": 0, "cost": 0.0, "tokens_in": 0, "tokens_out": 0}
        stats[model]["calls"] += 1
        stats[model]["cost"] += cost
        stats[model]["tokens_in"] += tokens_in
        stats[model]["tokens_out"] += tokens_out

    def _build_table(
        self,
        provider_stats: dict[str, dict],
        model_stats: dict[str, dict],
        totals: dict,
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

    def _format_model_section(self, model_stats: dict[str, dict]) -> list[str]:
        """Format the model breakdown section."""
        lines = [
            "║  MODEL BREAKDOWN (LLM Calls)                                                           ║",
            "╠════════════════════════════════════════╤═══════╤════════════╤════════════╤════════════╣",
            "║ Model                                  │ Calls │  Input Tok │ Output Tok │       Cost ║",
            "╠════════════════════════════════════════╪═══════╪════════════╪════════════╪════════════╣",
        ]

        for model, stats in sorted(model_stats.items(), key=lambda x: x[1]["cost"], reverse=True):
            model_display = model[-MODEL_COL_WIDTH:] if len(model) > MODEL_COL_WIDTH else model
            lines.append(
                f"║ {model_display:<{MODEL_COL_WIDTH}} │ {stats['calls']:>5} │ "
                f"{stats['tokens_in']:>10,} │ {stats['tokens_out']:>10,} │ ${stats['cost']:>9.4f} ║"
            )

        lines.append(
            "╠════════════════════════════════════════╧═══════╧════════════╧════════════╧════════════╣"
        )
        return lines

    def _format_provider_section(self, provider_stats: dict[str, dict]) -> list[str]:
        """Format the provider summary section."""
        lines = [
            "║  PROVIDER SUMMARY                                                                      ║",
            "╠══════════════════════════╤═══════╤════════════╤════════════╤════════════════════════════╣",
            "║ Provider                 │ Calls │  Input Tok │ Output Tok │ Cost                       ║",
            "╠══════════════════════════╪═══════╪════════════╪════════════╪════════════════════════════╣",
        ]

        for provider, stats in sorted(
            provider_stats.items(), key=lambda x: x[1]["cost"], reverse=True
        ):
            tok_in_str = f"{stats['tokens_in']:,}" if stats["tokens_in"] > 0 else "-"
            tok_out_str = f"{stats['tokens_out']:,}" if stats["tokens_out"] > 0 else "-"

            if provider in self.free_tier_providers:
                if stats["cost"] > 0:
                    cost_str = f"$0.00* (w/o free: ${stats['cost']:.4f})"
                else:
                    cost_str = "$0.00*  (free tier)"
            else:
                cost_str = f"${stats['cost']:.6f}"

            lines.append(
                f"║ {provider:<24} │ {stats['calls']:>5} │ {tok_in_str:>10} │ "
                f"{tok_out_str:>10} │ {cost_str:<26} ║"
            )

        return lines

    def _format_footer(self, totals: dict) -> list[str]:
        """Format the footer with totals."""
        lines = [
            "╠══════════════════════════╧═══════╧════════════╧════════════╧════════════════════════════╣",
        ]

        total_line = (
            f"TOTAL: {totals['calls']} calls │ {totals['input_tokens']:,} input │ "
            f"{totals['output_tokens']:,} output │ ${totals['cost_actual']:.6f}"
        )
        lines.append(f"║ {total_line:<88} ║")

        if totals["cost_potential"] > totals["cost_actual"]:
            potential_line = f"(without free tier: ${totals['cost_potential']:.6f})"
            lines.append(f"║ {potential_line:<88} ║")

        lines.extend(
            [
                "╠════════════════════════════════════════════════════════════════════════════════════════════╣",
                "║ * Free at current volume - would cost more at scale (see 'w/o free' for paid rates)      ║",
                "╚════════════════════════════════════════════════════════════════════════════════════════════╝",
            ]
        )

        return lines
