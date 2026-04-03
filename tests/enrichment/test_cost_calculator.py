"""
Test Cost Calculator - Comprehensive Cost Calculation Tests

Purpose:
    Unit tests for all cost calculation functionality. Tests cover:
    - OpenRouter cost calculations (known models, default fallback)
    - Google Places tiered pricing
    - Spotify free tier and extended quota
    - Runtime model registration (OCP - adding models without code changes)
    - Cost tracking and context filtering

Design Decisions:
    - Focus on business logic (cost calculations), not mocking internals
    - Test edge cases and tiered pricing boundaries
    - Verify OCP by testing runtime model registration
    - Test thread-safety of cost tracking

Usage:
    uv run pytest tests/test_cost_calculator.py -v
"""

import pytest

from local_pulse.pipeline.enrichment.pricing import (
    OPENROUTER_PRICING,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    APIProvider,
    CostCalculator,
)
from local_pulse.pipeline.metrics.cost_tracker import CostTracker

# =============================================================================
# OpenRouter Cost Calculation Tests
# =============================================================================


class TestOpenRouterCostCalculation:
    """Test OpenRouter cost calculation functionality."""

    def test_calculate_known_model_cost(self):
        """Test cost calculation for a known model (google/gemini-2.5-pro)."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=1_000_000,
            output_tokens=500_000,
        )
        # input: 1M tokens * $1.25/M = $1.25
        # output: 500K tokens * $10/M = $5.00
        expected = 1.25 + 5.00
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_calculate_flash_lite_model_cost(self):
        """Test cost calculation for flash-lite model (cheaper)."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-flash-lite",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        # input: 1M tokens * $0.10/M = $0.10
        # output: 1M tokens * $0.40/M = $0.40
        expected = 0.10 + 0.40
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_calculate_unknown_model_uses_default(self):
        """Test that unknown models fall back to default pricing."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="unknown-provider/unknown-model",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        # default: input $1.0/M, output $3.0/M
        expected = 1.0 + 3.0
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_calculate_cost_with_images(self):
        """Test cost calculation including image processing."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=100_000,
            output_tokens=50_000,
            images=1000,
        )
        # input: 100K * $1.25/M = $0.125
        # output: 50K * $10/M = $0.50
        # images: 1000 * $5.16/1000 = $5.16
        input_cost = (100_000 / 1_000_000) * 1.25
        output_cost = (50_000 / 1_000_000) * 10.0
        image_cost = (1000 / 1000) * 5.16
        expected = input_cost + output_cost + image_cost
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_calculate_cost_zero_images_no_image_cost(self):
        """Test that zero images doesn't add image cost."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=1000,
            output_tokens=500,
            images=0,
        )
        # Should only be input + output, no image cost
        input_cost = (1000 / 1_000_000) * 1.25
        output_cost = (500 / 1_000_000) * 10.0
        expected = input_cost + output_cost
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_calculate_cost_zero_tokens(self):
        """Test cost calculation with zero tokens returns zero."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=0,
            output_tokens=0,
        )
        assert cost == 0.0

    def test_flash_lite_no_image_pricing(self):
        """Test that flash-lite models have no image cost."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-flash-lite",
            input_tokens=1000,
            output_tokens=500,
            images=100,  # Even with images, should be $0 for flash-lite
        )
        # flash-lite has image_price_per_thousand = 0.0
        input_cost = (1000 / 1_000_000) * 0.10
        output_cost = (500 / 1_000_000) * 0.40
        expected = input_cost + output_cost  # No image cost
        assert cost == pytest.approx(expected, abs=1e-6)


# =============================================================================
# Google Places Cost Calculation Tests
# =============================================================================


class TestGooglePlacesCostCalculation:
    """Test Google Places tiered pricing calculation."""

    def test_tier_0_to_100k(self):
        """Test pricing for first tier (0-100K requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=0,
        )
        # 0-100K tier: $32/1000
        expected = (1000 / 1000) * 32.00
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_tier_100k_to_500k(self):
        """Test pricing for second tier (100K-500K requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=150_000,  # Already past 100K threshold
        )
        # 100K-500K tier: $25.60/1000
        expected = (1000 / 1000) * 25.60
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_tier_500k_to_1m(self):
        """Test pricing for third tier (500K-1M requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=600_000,
        )
        # 500K-1M tier: $19.20/1000
        expected = (1000 / 1000) * 19.20
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_tier_1m_to_5m(self):
        """Test pricing for fourth tier (1M-5M requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=2_000_000,
        )
        # 1M-5M tier: $9.60/1000
        expected = (1000 / 1000) * 9.60
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_tier_5m_plus(self):
        """Test pricing for highest tier (5M+ requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=6_000_000,
        )
        # 5M+ tier: $2.40/1000
        expected = (1000 / 1000) * 2.40
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_place_details_different_pricing(self):
        """Test that place_details has different pricing than text_search."""
        text_search_cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=0,
        )
        place_details_cost = CostCalculator.calculate_google_places_cost(
            operation="place_details",
            requests=1000,
            monthly_usage=0,
        )
        # place_details is cheaper: $17/1000 vs text_search $32/1000
        assert place_details_cost < text_search_cost
        assert place_details_cost == pytest.approx(17.00, abs=1e-6)

    def test_unknown_operation_uses_default(self):
        """Test that unknown operations use default (text_search_pro)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="unknown_operation",
            requests=1000,
            monthly_usage=0,
        )
        # Should use text_search_pro pricing: $32/1000
        expected = (1000 / 1000) * 32.00
        assert cost == pytest.approx(expected, abs=1e-6)


# =============================================================================
# Spotify Cost Calculation Tests
# =============================================================================


class TestSpotifyCostCalculation:
    """Test Spotify Web API cost calculation."""

    def test_free_tier_is_free(self):
        """Test that free tier requests cost $0."""
        cost = CostCalculator.calculate_spotify_cost(
            requests=100,
            hourly_usage=0,
            use_extended_quota=False,
        )
        assert cost == 0.0

    def test_extended_quota_under_threshold_is_free(self):
        """Test extended quota under threshold is still free."""
        cost = CostCalculator.calculate_spotify_cost(
            requests=1000,
            hourly_usage=5000,
            use_extended_quota=True,
        )
        # 5000 + 1000 = 6000, under 10000 threshold
        assert cost == 0.0

    def test_extended_quota_over_threshold_charges(self):
        """Test extended quota over threshold charges for excess."""
        cost = CostCalculator.calculate_spotify_cost(
            requests=2000,
            hourly_usage=9000,
            use_extended_quota=True,
        )
        # 9000 + 2000 = 11000, 1000 over threshold
        # $0.50 per 1000 = $0.0005 per request
        # 1000 excess * $0.0005 = $0.50
        expected = 1000 * (0.50 / 1000)
        assert cost == pytest.approx(expected, abs=1e-6)

    def test_zero_requests_returns_zero(self):
        """Test that zero requests returns zero cost."""
        cost = CostCalculator.calculate_spotify_cost(
            requests=0,
            hourly_usage=0,
        )
        assert cost == 0.0


# =============================================================================
# OCP Test - Adding Models Without Code Changes
# =============================================================================


class TestOpenClosedPrinciple:
    """Test that new models can be added without modifying cost_calculator.py."""

    def test_adding_model_without_code_changes(self):
        """
        Verify OCP: adding a model to OPENROUTER_PRICING works without
        modifying cost_calculator.py.
        """
        # Directly add to pricing dict (simulating config update)
        OPENROUTER_PRICING["ocp-test/new-model"] = {
            "input_price_per_million": 2.0,
            "output_price_per_million": 6.0,
            "image_price_per_thousand": 1.0,
            "context_limit": 50_000,
        }

        # Cost calculator uses it without any code changes
        cost = CostCalculator.calculate_openrouter_cost(
            model="ocp-test/new-model",
            input_tokens=500_000,
            output_tokens=250_000,
        )
        # input: 500K * $2.0/M = $1.00
        # output: 250K * $6.0/M = $1.50
        expected = 1.00 + 1.50
        assert cost == pytest.approx(expected, abs=1e-6)

        # Cleanup
        del OPENROUTER_PRICING["ocp-test/new-model"]


# =============================================================================
# Cost Tracker Context Tests
# =============================================================================


class TestCostTrackerContext:
    """Test cost tracker context tracking functionality."""

    @pytest.fixture(autouse=True)
    def _setup_tracker(self):
        self.tracker = CostTracker()

    def test_track_api_call_with_context(self):
        """Test tracking API call with poster context."""
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER,
            cost=0.001,
            metadata={"model": "test-model", "input_tokens": 100, "output_tokens": 50},
            poster_id="test-poster-123",
            run_id="test-run-456",
            stage="pre_enrichment",
        )

        calls, totals = self.tracker.snapshot_by_context(
            poster_id="test-poster-123", run_id="test-run-456", stage="pre_enrichment"
        )

        assert len(calls) == 1
        assert calls[0].poster_id == "test-poster-123"
        assert calls[0].run_id == "test-run-456"
        assert calls[0].stage == "pre_enrichment"
        assert totals["total_cost"] == 0.001
        assert totals["tokens_input_total"] == 100
        assert totals["tokens_output_total"] == 50

    def test_snapshot_by_poster_id(self):
        """Test snapshot filtering by poster_id only."""
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER,
            cost=0.001,
            poster_id="poster-1",
            run_id="run-1",
            stage="pre_enrichment",
        )
        self.tracker.track_api_call(
            provider=APIProvider.GOOGLE_PLACES,
            cost=0.002,
            poster_id="poster-2",
            run_id="run-2",
            stage="deep_enrichment",
        )

        calls, totals = self.tracker.snapshot_by_context(poster_id="poster-1")

        assert len(calls) == 1
        assert calls[0].poster_id == "poster-1"
        assert totals["total_cost"] == 0.001

    def test_snapshot_by_stage(self):
        """Test snapshot filtering by stage."""
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER,
            cost=0.001,
            poster_id="poster-1",
            stage="pre_enrichment",
        )
        self.tracker.track_api_call(
            provider=APIProvider.GOOGLE_PLACES,
            cost=0.002,
            poster_id="poster-1",
            stage="deep_enrichment",
        )

        calls, totals = self.tracker.snapshot_by_context(stage="pre_enrichment")

        assert len(calls) == 1
        assert calls[0].stage == "pre_enrichment"
        assert totals["total_cost"] == 0.001

    def test_snapshot_empty_context(self):
        """Test snapshot with no matching context."""
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER, cost=0.001, poster_id="poster-1"
        )

        calls, totals = self.tracker.snapshot_by_context(poster_id="poster-999")

        assert len(calls) == 0
        assert totals["total_cost"] == 0.0

    def test_costs_aggregate_by_provider(self):
        """Test that costs are correctly aggregated by provider."""
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER,
            cost=0.001,
            poster_id="poster-1",
        )
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER,
            cost=0.002,
            poster_id="poster-1",
        )
        self.tracker.track_api_call(
            provider=APIProvider.GOOGLE_PLACES,
            cost=0.010,
            poster_id="poster-1",
        )

        calls, totals = self.tracker.snapshot_by_context(poster_id="poster-1")

        assert len(calls) == 3
        assert totals["total_cost"] == pytest.approx(0.013, abs=1e-6)
        assert totals["costs_by_provider"]["openrouter"] == pytest.approx(0.003, abs=1e-6)
        assert totals["costs_by_provider"]["google_places"] == pytest.approx(0.010, abs=1e-6)


# =============================================================================
# CostTracker Delegation Tests
# =============================================================================


class TestCostTrackerDelegation:
    """Test that CostTracker correctly delegates to CostCalculator."""

    @pytest.fixture(autouse=True)
    def _setup_tracker(self):
        self.tracker = CostTracker()

    def test_tracker_delegates_openrouter_calculation(self):
        """Test CostTracker.calculate_openrouter_cost delegates correctly."""
        tracker_cost = self.tracker.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=1000,
            output_tokens=500,
        )
        calculator_cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=1000,
            output_tokens=500,
        )
        assert tracker_cost == calculator_cost

    def test_tracker_delegates_google_places_calculation(self):
        """Test CostTracker.calculate_google_places_cost delegates correctly."""
        tracker_cost = self.tracker.calculate_google_places_cost(
            operation="text_search",
            requests=10,
        )
        calculator_cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=10,
        )
        assert tracker_cost == calculator_cost

    def test_tracker_delegates_spotify_calculation(self):
        """Test CostTracker.calculate_spotify_cost delegates correctly."""
        tracker_cost = self.tracker.calculate_spotify_cost(
            requests=5,
        )
        calculator_cost = CostCalculator.calculate_spotify_cost(
            requests=5,
        )
        assert tracker_cost == calculator_cost
