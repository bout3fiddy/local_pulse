"""
Test Cost Calculator - Comprehensive Cost Calculation Tests

Purpose:
    Unit tests for all cost calculation functionality. Tests cover:
    - OpenRouter cost calculations (known models, default fallback)
    - Google Places tiered pricing
    - Spotify free tier and extended quota
    - Firecrawl operations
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

import unittest
from typing import Any
from unittest.mock import AsyncMock, patch

from local_pulse.pipeline.enrichment.pricing import (
    OPENROUTER_PRICING,
    register_openrouter_model,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    FIRECRAWL_OPERATION_CALCULATORS,
    APIProvider,
    CostCalculationError,
    CostCalculator,
)
from local_pulse.pipeline.metrics.cost_tracker import CostTracker

# =============================================================================
# OpenRouter Cost Calculation Tests
# =============================================================================


class TestOpenRouterCostCalculation(unittest.TestCase):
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
        self.assertAlmostEqual(cost, expected, places=6)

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
        self.assertAlmostEqual(cost, expected, places=6)

    def test_calculate_unknown_model_uses_default(self):
        """Test that unknown models fall back to default pricing."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="unknown-provider/unknown-model",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        # default: input $1.0/M, output $3.0/M
        expected = 1.0 + 3.0
        self.assertAlmostEqual(cost, expected, places=6)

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
        self.assertAlmostEqual(cost, expected, places=6)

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
        self.assertAlmostEqual(cost, expected, places=6)

    def test_calculate_cost_zero_tokens(self):
        """Test cost calculation with zero tokens returns zero."""
        cost = CostCalculator.calculate_openrouter_cost(
            model="google/gemini-2.5-pro",
            input_tokens=0,
            output_tokens=0,
        )
        self.assertEqual(cost, 0.0)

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
        self.assertAlmostEqual(cost, expected, places=6)


# =============================================================================
# Google Places Cost Calculation Tests
# =============================================================================


class TestGooglePlacesCostCalculation(unittest.TestCase):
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
        self.assertAlmostEqual(cost, expected, places=6)

    def test_tier_100k_to_500k(self):
        """Test pricing for second tier (100K-500K requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=150_000,  # Already past 100K threshold
        )
        # 100K-500K tier: $25.60/1000
        expected = (1000 / 1000) * 25.60
        self.assertAlmostEqual(cost, expected, places=6)

    def test_tier_500k_to_1m(self):
        """Test pricing for third tier (500K-1M requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=600_000,
        )
        # 500K-1M tier: $19.20/1000
        expected = (1000 / 1000) * 19.20
        self.assertAlmostEqual(cost, expected, places=6)

    def test_tier_1m_to_5m(self):
        """Test pricing for fourth tier (1M-5M requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=2_000_000,
        )
        # 1M-5M tier: $9.60/1000
        expected = (1000 / 1000) * 9.60
        self.assertAlmostEqual(cost, expected, places=6)

    def test_tier_5m_plus(self):
        """Test pricing for highest tier (5M+ requests)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="text_search",
            requests=1000,
            monthly_usage=6_000_000,
        )
        # 5M+ tier: $2.40/1000
        expected = (1000 / 1000) * 2.40
        self.assertAlmostEqual(cost, expected, places=6)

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
        self.assertLess(place_details_cost, text_search_cost)
        self.assertAlmostEqual(place_details_cost, 17.00, places=6)

    def test_unknown_operation_uses_default(self):
        """Test that unknown operations use default (text_search_pro)."""
        cost = CostCalculator.calculate_google_places_cost(
            operation="unknown_operation",
            requests=1000,
            monthly_usage=0,
        )
        # Should use text_search_pro pricing: $32/1000
        expected = (1000 / 1000) * 32.00
        self.assertAlmostEqual(cost, expected, places=6)


# =============================================================================
# Spotify Cost Calculation Tests
# =============================================================================


class TestSpotifyCostCalculation(unittest.TestCase):
    """Test Spotify Web API cost calculation."""

    def test_free_tier_is_free(self):
        """Test that free tier requests cost $0."""
        cost = CostCalculator.calculate_spotify_cost(
            operation="search",
            requests=100,
            hourly_usage=0,
            use_extended_quota=False,
        )
        self.assertEqual(cost, 0.0)

    def test_extended_quota_under_threshold_is_free(self):
        """Test extended quota under threshold is still free."""
        cost = CostCalculator.calculate_spotify_cost(
            operation="search",
            requests=1000,
            hourly_usage=5000,
            use_extended_quota=True,
        )
        # 5000 + 1000 = 6000, under 10000 threshold
        self.assertEqual(cost, 0.0)

    def test_extended_quota_over_threshold_charges(self):
        """Test extended quota over threshold charges for excess."""
        cost = CostCalculator.calculate_spotify_cost(
            operation="search",
            requests=2000,
            hourly_usage=9000,
            use_extended_quota=True,
        )
        # 9000 + 2000 = 11000, 1000 over threshold
        # $0.50 per 1000 = $0.0005 per request
        # 1000 excess * $0.0005 = $0.50
        expected = 1000 * (0.50 / 1000)
        self.assertAlmostEqual(cost, expected, places=6)

    def test_zero_requests_returns_zero(self):
        """Test that zero requests returns zero cost."""
        cost = CostCalculator.calculate_spotify_cost(
            operation="search",
            requests=0,
            hourly_usage=0,
        )
        self.assertEqual(cost, 0.0)


# =============================================================================
# Firecrawl Cost Calculation Tests
# =============================================================================


class TestFirecrawlCostCalculation(unittest.TestCase):
    """Test Firecrawl cost calculation functionality."""

    def test_calculate_firecrawl_scrape_cost_basic(self):
        """Test basic scrape cost calculation."""
        cost = CostCalculator.calculate_firecrawl_cost("scrape", 1)
        expected_cost = 0.005  # $0.005 per scrape
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_scrape_cost_with_pdf(self):
        """Test scrape cost calculation with PDF parsing."""
        cost = CostCalculator.calculate_firecrawl_cost("scrape", 1, has_pdf=True, pdf_pages=5)
        expected_cost = 0.005 + (0.001 * 5)  # Base + PDF pages
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_scrape_cost_stealth_mode(self):
        """Test scrape cost calculation with stealth mode."""
        cost = CostCalculator.calculate_firecrawl_cost("scrape", 1, stealth_mode=True)
        expected_cost = 0.005 * 4  # 4x cost for stealth mode
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_scrape_cost_combined(self):
        """Test scrape cost calculation with multiple factors."""
        cost = CostCalculator.calculate_firecrawl_cost(
            "scrape", 2, has_pdf=True, pdf_pages=3, stealth_mode=True
        )
        # Cost calculation: (base_cost * pages + pdf_page_cost * pdf_pages) * stealth_multiplier
        base_cost = (0.005 * 2) + (0.001 * 3)  # Base + PDF
        expected_cost = base_cost * 4  # Then multiplied by stealth
        self.assertAlmostEqual(cost, expected_cost, places=6)

    def test_calculate_firecrawl_search_cost(self):
        """Test search cost calculation."""
        cost = CostCalculator.calculate_firecrawl_cost("search", 5)
        expected_cost = 0.001 * 5  # $0.001 per search result
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_extract_cost(self):
        """Test extract cost calculation."""
        cost = CostCalculator.calculate_firecrawl_cost("extract", 1)
        expected_cost = 0.000002 * 1000  # Rough estimate for typical extract
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_unknown_operation(self):
        """Test unknown operation types fail fast with explicit error."""
        with self.assertRaises(CostCalculationError) as exc:
            CostCalculator.calculate_firecrawl_cost("unknown", 1)

        self.assertIn("Unknown Firecrawl operation type", str(exc.exception))

    def test_calculate_firecrawl_missing_calculator_raises(self):
        """Test missing calculator registration fails without fallback."""
        with patch.dict(FIRECRAWL_OPERATION_CALCULATORS, {"scrape": None}, clear=False):
            with self.assertRaises(CostCalculationError) as exc:
                CostCalculator.calculate_firecrawl_cost("scrape", 1)

        self.assertIn("No Firecrawl calculator registered", str(exc.exception))


# =============================================================================
# OCP Test - Adding Models Without Code Changes
# =============================================================================


class TestOpenClosedPrinciple(unittest.TestCase):
    """Test that new models can be added without modifying cost_calculator.py."""

    def test_register_new_model_at_runtime(self):
        """Test adding a new model via register_openrouter_model."""
        # Register a new model
        register_openrouter_model(
            model_name="test-provider/test-model",
            input_price_per_million=0.50,
            output_price_per_million=1.50,
            image_price_per_thousand=0.25,
            context_limit=200_000,
        )

        # Verify it's in the pricing dict
        self.assertIn("test-provider/test-model", OPENROUTER_PRICING)

        # Calculate cost using the new model
        cost = CostCalculator.calculate_openrouter_cost(
            model="test-provider/test-model",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        # input: 1M * $0.50/M = $0.50
        # output: 1M * $1.50/M = $1.50
        expected = 0.50 + 1.50
        self.assertAlmostEqual(cost, expected, places=6)

        # Cleanup
        del OPENROUTER_PRICING["test-provider/test-model"]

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
        self.assertAlmostEqual(cost, expected, places=6)

        # Cleanup
        del OPENROUTER_PRICING["ocp-test/new-model"]


# =============================================================================
# Cost Tracker Context Tests
# =============================================================================


class TestCostTrackerContext(unittest.TestCase):
    """Test cost tracker context tracking functionality."""

    def setUp(self):
        """Set up test fixtures."""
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

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].poster_id, "test-poster-123")
        self.assertEqual(calls[0].run_id, "test-run-456")
        self.assertEqual(calls[0].stage, "pre_enrichment")
        self.assertEqual(totals["total_cost"], 0.001)
        self.assertEqual(totals["tokens_input_total"], 100)
        self.assertEqual(totals["tokens_output_total"], 50)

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

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].poster_id, "poster-1")
        self.assertEqual(totals["total_cost"], 0.001)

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

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].stage, "pre_enrichment")
        self.assertEqual(totals["total_cost"], 0.001)

    def test_snapshot_empty_context(self):
        """Test snapshot with no matching context."""
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER, cost=0.001, poster_id="poster-1"
        )

        calls, totals = self.tracker.snapshot_by_context(poster_id="poster-999")

        self.assertEqual(len(calls), 0)
        self.assertEqual(totals["total_cost"], 0.0)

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

        self.assertEqual(len(calls), 3)
        self.assertAlmostEqual(totals["total_cost"], 0.013, places=6)
        self.assertAlmostEqual(totals["costs_by_provider"]["openrouter"], 0.003, places=6)
        self.assertAlmostEqual(totals["costs_by_provider"]["google_places"], 0.010, places=6)


# =============================================================================
# Cost Tracker Database Flush Tests
# =============================================================================


class TestCostTrackerDatabaseFlush(unittest.TestCase):
    """Test cost tracker database flush functionality."""

    def setUp(self):
        """Set up test fixtures."""
        self.tracker = CostTracker()

    def test_flush_to_db_structure(self):
        """Test that flush_to_db creates correct data structure."""
        import asyncio
        import uuid

        poster_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())
        stage = "pre_enrichment"

        # Track some API calls
        self.tracker.track_api_call(
            provider=APIProvider.OPENROUTER,
            cost=0.001,
            metadata={"model": "test-model", "input_tokens": 100, "output_tokens": 50},
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
        self.tracker.track_api_call(
            provider=APIProvider.GOOGLE_PLACES,
            cost=0.002,
            metadata={"queries": 1},
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

        # Mock database connection
        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock()

        async def test_flush():
            await self.tracker.flush_to_db(poster_id, run_id, stage, mock_conn)
            # Verify execute was called (for insert and upsert)
            self.assertGreaterEqual(mock_conn.execute.call_count, 1)

        asyncio.run(test_flush())


# =============================================================================
# CostTracker Delegation Tests
# =============================================================================


class TestCostTrackerDelegation(unittest.TestCase):
    """Test that CostTracker correctly delegates to CostCalculator."""

    def setUp(self):
        """Set up test fixtures."""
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
        self.assertEqual(tracker_cost, calculator_cost)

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
        self.assertEqual(tracker_cost, calculator_cost)

    def test_tracker_delegates_spotify_calculation(self):
        """Test CostTracker.calculate_spotify_cost delegates correctly."""
        tracker_cost = self.tracker.calculate_spotify_cost(
            operation="search",
            requests=5,
        )
        calculator_cost = CostCalculator.calculate_spotify_cost(
            operation="search",
            requests=5,
        )
        self.assertEqual(tracker_cost, calculator_cost)

    def test_tracker_delegates_firecrawl_calculation(self):
        """Test CostTracker.calculate_firecrawl_cost delegates correctly."""
        tracker_cost = self.tracker.calculate_firecrawl_cost(
            operation_type="scrape",
            pages=2,
        )
        calculator_cost = CostCalculator.calculate_firecrawl_cost(
            operation_type="scrape",
            pages=2,
        )
        self.assertEqual(tracker_cost, calculator_cost)


# =============================================================================
# Firecrawl Operation Calculator Tests (Strategy Pattern)
# =============================================================================


class TestScrapeCostCalculatorClass(unittest.TestCase):
    """Test ScrapeCostCalculator class directly."""

    def setUp(self):
        """Set up test fixtures."""
        from local_pulse.pipeline.metrics.cost_calculator_core import ScrapeCostCalculator

        self.calculator = ScrapeCostCalculator()
        self.pricing = {
            "base_cost": 0.005,
            "pdf_page_cost": 0.001,
            "stealth_multiplier": 4.0,
        }

    def test_scrape_cost_calculator_basic(self):
        """Test basic scrape cost calculation with single page."""
        cost = self.calculator.calculate(self.pricing, pages=1)
        expected = 0.005  # base_cost * 1 page
        self.assertAlmostEqual(cost, expected, places=6)

    def test_scrape_cost_calculator_multiple_pages(self):
        """Test scrape cost with multiple pages."""
        cost = self.calculator.calculate(self.pricing, pages=5)
        expected = 0.005 * 5  # base_cost * 5 pages
        self.assertAlmostEqual(cost, expected, places=6)

    def test_scrape_cost_calculator_with_pdf(self):
        """Test scrape cost calculation with PDF page costs."""
        cost = self.calculator.calculate(self.pricing, pages=1, has_pdf=True, pdf_pages=10)
        # base_cost * 1 + pdf_page_cost * 10
        expected = 0.005 + (0.001 * 10)
        self.assertAlmostEqual(cost, expected, places=6)

    def test_scrape_cost_calculator_pdf_without_flag(self):
        """Test that pdf_pages is ignored when has_pdf is False."""
        cost = self.calculator.calculate(self.pricing, pages=1, has_pdf=False, pdf_pages=10)
        # Only base cost, PDF pages ignored
        expected = 0.005
        self.assertAlmostEqual(cost, expected, places=6)

    def test_scrape_cost_calculator_stealth_mode(self):
        """Test scrape cost calculation with stealth mode multiplier."""
        cost = self.calculator.calculate(self.pricing, pages=1, stealth_mode=True)
        # base_cost * 1 * stealth_multiplier
        expected = 0.005 * 4.0
        self.assertAlmostEqual(cost, expected, places=6)

    def test_scrape_cost_calculator_combined_pdf_and_stealth(self):
        """Test scrape cost with both PDF and stealth mode."""
        cost = self.calculator.calculate(
            self.pricing, pages=2, has_pdf=True, pdf_pages=5, stealth_mode=True
        )
        # (base_cost * pages + pdf_page_cost * pdf_pages) * stealth_multiplier
        base = (0.005 * 2) + (0.001 * 5)  # 0.015
        expected = base * 4.0  # 0.06
        self.assertAlmostEqual(cost, expected, places=6)

    def test_scrape_cost_calculator_zero_pages(self):
        """Test scrape cost with zero pages returns zero."""
        cost = self.calculator.calculate(self.pricing, pages=0)
        expected = 0.0
        self.assertAlmostEqual(cost, expected, places=6)


class TestExtractCostCalculatorClass(unittest.TestCase):
    """Test ExtractCostCalculator class directly."""

    def setUp(self):
        """Set up test fixtures."""
        from local_pulse.pipeline.metrics.cost_calculator_core import ExtractCostCalculator

        self.calculator = ExtractCostCalculator()
        self.pricing = {
            "base_cost_per_token": 0.000002,
            "output_multiplier": 1.5,
        }

    def test_extract_cost_calculator_tokens(self):
        """Test extract cost calculation (token-based)."""
        # Extract calculator uses base_cost_per_token * 1000 (fixed estimate)
        cost = self.calculator.calculate(self.pricing, pages=1)
        expected = 0.000002 * 1000  # $0.002
        self.assertAlmostEqual(cost, expected, places=6)

    def test_extract_cost_calculator_ignores_pages(self):
        """Test that extract cost is independent of pages parameter."""
        cost_1_page = self.calculator.calculate(self.pricing, pages=1)
        cost_10_pages = self.calculator.calculate(self.pricing, pages=10)
        # Extract calculator ignores pages, always uses token-based calculation
        self.assertEqual(cost_1_page, cost_10_pages)

    def test_extract_cost_calculator_ignores_pdf_params(self):
        """Test that extract cost ignores PDF parameters."""
        cost = self.calculator.calculate(self.pricing, pages=1, has_pdf=True, pdf_pages=100)
        expected = 0.000002 * 1000  # PDF params ignored
        self.assertAlmostEqual(cost, expected, places=6)

    def test_extract_cost_calculator_ignores_stealth_mode(self):
        """Test that extract cost ignores stealth mode."""
        cost = self.calculator.calculate(self.pricing, pages=1, stealth_mode=True)
        expected = 0.000002 * 1000  # Stealth ignored
        self.assertAlmostEqual(cost, expected, places=6)

    def test_extract_cost_calculator_different_token_price(self):
        """Test extract cost with different token pricing."""
        custom_pricing = {"base_cost_per_token": 0.00001}
        cost = self.calculator.calculate(custom_pricing, pages=1)
        expected = 0.00001 * 1000  # $0.01
        self.assertAlmostEqual(cost, expected, places=6)


class TestSearchCostCalculatorClass(unittest.TestCase):
    """Test SearchCostCalculator class directly."""

    def setUp(self):
        """Set up test fixtures."""
        from local_pulse.pipeline.metrics.cost_calculator_core import SearchCostCalculator

        self.calculator = SearchCostCalculator()
        self.pricing = {
            "base_cost": 0.001,
            "stealth_multiplier": 4.0,
        }

    def test_search_cost_calculator_volume(self):
        """Test search cost calculation with volume pricing."""
        cost = self.calculator.calculate(self.pricing, pages=10)
        expected = 0.001 * 10  # base_cost * pages
        self.assertAlmostEqual(cost, expected, places=6)

    def test_search_cost_calculator_single_result(self):
        """Test search cost for single result."""
        cost = self.calculator.calculate(self.pricing, pages=1)
        expected = 0.001
        self.assertAlmostEqual(cost, expected, places=6)

    def test_search_cost_calculator_stealth_mode(self):
        """Test search cost calculation with stealth mode."""
        cost = self.calculator.calculate(self.pricing, pages=5, stealth_mode=True)
        # base_cost * pages * stealth_multiplier
        expected = 0.001 * 5 * 4.0  # 0.02
        self.assertAlmostEqual(cost, expected, places=6)

    def test_search_cost_calculator_ignores_pdf_params(self):
        """Test that search cost ignores PDF parameters."""
        cost = self.calculator.calculate(self.pricing, pages=5, has_pdf=True, pdf_pages=100)
        expected = 0.001 * 5  # PDF params ignored
        self.assertAlmostEqual(cost, expected, places=6)

    def test_search_cost_calculator_zero_pages(self):
        """Test search cost with zero pages returns zero."""
        cost = self.calculator.calculate(self.pricing, pages=0)
        expected = 0.0
        self.assertAlmostEqual(cost, expected, places=6)

    def test_search_cost_calculator_large_volume(self):
        """Test search cost with large volume of results."""
        cost = self.calculator.calculate(self.pricing, pages=1000)
        expected = 0.001 * 1000  # $1.00
        self.assertAlmostEqual(cost, expected, places=6)


class TestFirecrawlCalculatorRegistry(unittest.TestCase):
    """Test Firecrawl calculator registry functionality."""

    def test_registry_contains_all_operations(self):
        """Test that registry contains calculators for all operation types."""
        from local_pulse.pipeline.metrics.cost_calculator_core import FIRECRAWL_OPERATION_CALCULATORS

        self.assertIn("scrape", FIRECRAWL_OPERATION_CALCULATORS)
        self.assertIn("extract", FIRECRAWL_OPERATION_CALCULATORS)
        self.assertIn("search", FIRECRAWL_OPERATION_CALCULATORS)

    def test_registry_instances_are_calculators(self):
        """Test that registry contains FirecrawlOperationCalculator instances."""
        from local_pulse.pipeline.metrics.cost_calculator_core import (
            FIRECRAWL_OPERATION_CALCULATORS,
            FirecrawlOperationCalculator,
        )

        for name, calculator in FIRECRAWL_OPERATION_CALCULATORS.items():
            self.assertIsInstance(
                calculator,
                FirecrawlOperationCalculator,
                f"Calculator for {name} is not a FirecrawlOperationCalculator",
            )

    def test_cost_calculator_uses_registry(self):
        """Test that CostCalculator.calculate_firecrawl_cost uses the registry."""
        from local_pulse.pipeline.enrichment.pricing import FIRECRAWL_PRICING
        from local_pulse.pipeline.metrics.cost_calculator_core import (
            FIRECRAWL_OPERATION_CALCULATORS,
        )

        scrape_pricing: dict[str, Any] = dict(FIRECRAWL_PRICING["scrape"])
        direct_cost = FIRECRAWL_OPERATION_CALCULATORS["scrape"].calculate(scrape_pricing, pages=2)
        calculator_cost = CostCalculator.calculate_firecrawl_cost("scrape", pages=2)
        self.assertAlmostEqual(direct_cost, calculator_cost, places=6)


if __name__ == "__main__":
    unittest.main()
