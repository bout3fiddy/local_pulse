"""Tests for CostSummaryFormatter."""

from unittest.mock import MagicMock

import pytest


class TestCostSummaryFormatter:
    """Tests for the CostSummaryFormatter class."""

    @pytest.fixture
    def formatter(self):
        from local_pulse.ingestion.core.combined_processor import CostSummaryFormatter
        return CostSummaryFormatter()

    @pytest.fixture
    def sample_rows(self):
        """Create mock database rows for testing."""
        return [
            self._make_row("openrouter", "gpt-4", 1000, 500, 0.05),
            self._make_row("openrouter", "gpt-4", 800, 400, 0.04),
            self._make_row("google_places", None, 0, 0, 0.01),
            self._make_row("spotify", None, 0, 0, 0.0),
        ]

    def _make_row(self, provider, model, tokens_in, tokens_out, cost):
        """Create a mock row that behaves like asyncpg.Record."""
        row = MagicMock()
        row.__getitem__ = lambda self, key: {
            "provider": provider,
            "model": model,
            "tokens_input": tokens_in,
            "tokens_output": tokens_out,
            "cost_usd": cost,
        }[key]
        return row

    def test_format_returns_empty_list_for_no_rows(self, formatter):
        result = formatter.format([])
        assert result == []

    def test_format_returns_lines_for_valid_rows(self, formatter, sample_rows):
        result = formatter.format(sample_rows)

        assert len(result) > 0
        assert any("COST SUMMARY" in line for line in result)
        assert any("PROVIDER SUMMARY" in line for line in result)

    def test_free_tier_providers_show_asterisk(self, formatter, sample_rows):
        result = formatter.format(sample_rows)
        output = "\n".join(result)

        assert "$0.00*" in output or "free tier" in output

    def test_model_breakdown_included_when_models_present(self, formatter, sample_rows):
        result = formatter.format(sample_rows)
        output = "\n".join(result)

        assert "MODEL BREAKDOWN" in output
        assert "gpt-4" in output

    def test_aggregates_stats_correctly(self, formatter):
        rows = [
            self._make_row("openrouter", "gpt-4", 100, 50, 0.01),
            self._make_row("openrouter", "gpt-4", 200, 100, 0.02),
        ]

        provider_stats, model_stats, totals = formatter._aggregate_stats(rows)

        assert provider_stats["openrouter"]["calls"] == 2
        assert provider_stats["openrouter"]["tokens_in"] == 300
        assert provider_stats["openrouter"]["tokens_out"] == 150
        assert provider_stats["openrouter"]["cost"] == pytest.approx(0.03)

        assert model_stats["gpt-4"]["calls"] == 2

        assert totals["calls"] == 2
        assert totals["input_tokens"] == 300
        assert totals["output_tokens"] == 150

    def test_free_tier_excluded_from_actual_cost(self, formatter):
        rows = [
            self._make_row("openrouter", "gpt-4", 100, 50, 0.05),
            self._make_row("google_places", None, 0, 0, 0.02),
            self._make_row("spotify", None, 0, 0, 0.01),
        ]

        _, _, totals = formatter._aggregate_stats(rows)

        assert totals["cost_actual"] == pytest.approx(0.05)
        assert totals["cost_potential"] == pytest.approx(0.08)

    def test_custom_free_tier_providers(self):
        from local_pulse.ingestion.core.combined_processor import CostSummaryFormatter

        custom_formatter = CostSummaryFormatter(
            free_tier_providers=frozenset({"custom_provider"})
        )

        rows = [
            self._make_row("custom_provider", None, 0, 0, 0.10),
            self._make_row("other_provider", None, 0, 0, 0.05),
        ]

        _, _, totals = custom_formatter._aggregate_stats(rows)

        assert totals["cost_actual"] == pytest.approx(0.05)
        assert totals["cost_potential"] == pytest.approx(0.15)
