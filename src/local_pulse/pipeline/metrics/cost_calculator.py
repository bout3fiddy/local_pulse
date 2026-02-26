"""
Cost Calculator Utility - API Usage Cost Tracking and Calculation.

Facade module that re-exports cost calculation, tracking, and persistence helpers.
"""

from local_pulse.pipeline.metrics.cost_calculator_core import (
    FIRECRAWL_DEFAULT_COST,
    FIRECRAWL_OPERATION_CALCULATORS,
    GOOGLE_PLACES_DEFAULT_TIER_KEY,
    GOOGLE_PLACES_PRICING_TIERS,
    APICall,
    APIProvider,
    CostCalculationError,
    CostCalculator,
    ExtractCostCalculator,
    FirecrawlOperationCalculator,
    ScrapeCostCalculator,
    SearchCostCalculator,
)
from local_pulse.pipeline.metrics.cost_repository import CostRepository, CostRepositoryProtocol
from local_pulse.pipeline.metrics.cost_tracker import CostTracker, get_global_cost_tracker

__all__ = [
    "APICall",
    "APIProvider",
    "CostCalculationError",
    "CostCalculator",
    "CostRepository",
    "CostRepositoryProtocol",
    "CostTracker",
    "get_global_cost_tracker",
    "FIRECRAWL_DEFAULT_COST",
    "FIRECRAWL_OPERATION_CALCULATORS",
    "FirecrawlOperationCalculator",
    "ScrapeCostCalculator",
    "ExtractCostCalculator",
    "SearchCostCalculator",
    "GOOGLE_PLACES_DEFAULT_TIER_KEY",
    "GOOGLE_PLACES_PRICING_TIERS",
]
