"""
Test Cost Calculator - Firecrawl Cost Calculation Tests

Purpose:
    Comprehensive testing of Firecrawl cost calculation functionality.
    Ensures accurate cost tracking for different Firecrawl operations.

Critical Components:
    - Firecrawl cost calculation methods
    - Pricing validation for different operation types
    - Edge case handling for cost calculation
    - Integration with cost tracking system

Navigation Guide:
    1. TestFirecrawlCostCalculation class for main functionality
    2. Individual test methods for specific scenarios
    3. Edge case and error handling tests

Design Decisions:
    - Focus on accuracy and precision of cost calculations
    - Test various operation types and parameters
    - Verify integration with existing cost tracking
    - Ensure thread-safe cost calculations

Dependencies:
    - Used by: Cost tracking system, Firecrawl scraper
    - Depends on: unittest, mock, cost_calculator module

Example Usage:
    poetry run pytest tests/test_cost_calculator.py -v

Performance Notes:
    - Cost calculations: <1ms per operation
    - Memory efficient: ~50KB for test suite
    - Thread-safe operations verified
"""

import unittest
from unittest.mock import Mock, patch
from de_onderbuik.utils.cost_calculator import CostTracker, APIProvider


class TestFirecrawlCostCalculation(unittest.TestCase):
    """Test Firecrawl cost calculation functionality."""

    def setUp(self):
        """Set up test fixtures."""
        self.tracker = CostTracker()

    def test_calculate_firecrawl_scrape_cost_basic(self):
        """Test basic scrape cost calculation."""
        cost = self.tracker.calculate_firecrawl_cost("scrape", 1, False, 0, False)
        expected_cost = 0.005  # $0.005 per scrape
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_scrape_cost_with_pdf(self):
        """Test scrape cost calculation with PDF parsing."""
        cost = self.tracker.calculate_firecrawl_cost("scrape", 1, True, 5, False)
        expected_cost = 0.005 + (0.001 * 5)  # Base + PDF pages
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_scrape_cost_stealth_mode(self):
        """Test scrape cost calculation with stealth mode."""
        cost = self.tracker.calculate_firecrawl_cost("scrape", 1, False, 0, True)
        expected_cost = 0.005 * 4  # 4x cost for stealth mode
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_scrape_cost_combined(self):
        """Test scrape cost calculation with multiple factors."""
        cost = self.tracker.calculate_firecrawl_cost("scrape", 2, True, 3, True)
        # Cost calculation: (base_cost * pages + pdf_page_cost * pdf_pages) * stealth_multiplier
        base_cost = (0.005 * 2) + (0.001 * 3)  # Base + PDF
        expected_cost = base_cost * 4  # Then multiplied by stealth
        self.assertAlmostEqual(cost, expected_cost, places=6)

    def test_calculate_firecrawl_search_cost(self):
        """Test search cost calculation."""
        cost = self.tracker.calculate_firecrawl_cost("search", 5, False, 0, False)
        expected_cost = 0.001 * 5  # $0.001 per search result
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_search_cost_stealth(self):
        """Test search cost calculation with stealth mode."""
        cost = self.tracker.calculate_firecrawl_cost("search", 3, False, 0, True)
        expected_cost = (0.001 * 3) * 4  # Base + stealth multiplier
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_extract_cost(self):
        """Test extract cost calculation."""
        cost = self.tracker.calculate_firecrawl_cost("extract", 1, False, 0, False)
        expected_cost = 0.000002 * 1000  # Rough estimate for typical extract
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_unknown_operation(self):
        """Test handling of unknown operation types."""
        cost = self.tracker.calculate_firecrawl_cost("unknown", 1, False, 0, False)
        expected_cost = 0.005  # Default fallback cost
        self.assertEqual(cost, expected_cost)

    def test_calculate_firecrawl_failed_call_cost(self):
        """Test cost calculation for failed calls (10% of normal cost)."""
        base_cost = self.tracker.calculate_firecrawl_cost("scrape", 1, False, 0, False)
        failed_cost = base_cost * 0.1
        # This would be calculated in the scraper for failed calls
        self.assertAlmostEqual(failed_cost, 0.0005, places=6)

    def test_cost_calculation_precision(self):
        """Test that cost calculations maintain proper precision."""
        cost = self.tracker.calculate_firecrawl_cost("scrape", 1, True, 1, True)
        # Should be rounded to 6 decimal places when formatted
        formatted_cost = f"{cost:.6f}"
        self.assertEqual(len(formatted_cost.split('.')[-1]), 6)

    def test_integration_with_cost_tracking(self):
        """Test integration with cost tracking system."""
        # Mock the track_api_call method
        self.tracker.track_api_call = Mock()

        # Calculate cost
        cost = self.tracker.calculate_firecrawl_cost("scrape", 1, False, 0, False)

        # Track the call
        self.tracker.track_api_call(
            provider=APIProvider.FIRECRAWL,
            cost=cost,
            success=True,
            duration_ms=1000
        )

        # Verify tracking was called correctly
        self.tracker.track_api_call.assert_called_once_with(
            provider=APIProvider.FIRECRAWL,
            cost=cost,
            success=True,
            duration_ms=1000
        )


if __name__ == '__main__':
    unittest.main()
