"""
Core cost calculation primitives.

Holds provider enums, calculators, and pricing tier helpers.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from local_pulse.pipeline.enrichment.constants import (
    GOOGLE_PLACES_TIER_1M,
    GOOGLE_PLACES_TIER_5M,
    GOOGLE_PLACES_TIER_100K,
    GOOGLE_PLACES_TIER_500K,
)
from local_pulse.pipeline.enrichment.pricing import (
    FIRECRAWL_PRICING,
    SPOTIFY_PRICING,
    get_model_pricing,
    get_places_operation_pricing,
)

logger = logging.getLogger(__name__)

# =============================================================================
# Google Places Pricing Tiers (OCP - Data-Driven Configuration)
# =============================================================================

GOOGLE_PLACES_PRICING_TIERS: list[tuple[int, str]] = [
    (GOOGLE_PLACES_TIER_100K, "0_to_100k"),
    (GOOGLE_PLACES_TIER_500K, "100k_to_500k"),
    (GOOGLE_PLACES_TIER_1M, "500k_to_1m"),
    (GOOGLE_PLACES_TIER_5M, "1m_to_5m"),
]
GOOGLE_PLACES_DEFAULT_TIER_KEY = "5m_plus"


# =============================================================================
# Firecrawl Operation Cost Calculators (OCP - Strategy Pattern)
# =============================================================================


class FirecrawlOperationCalculator(ABC):
    """Abstract base class for Firecrawl operation cost calculators."""

    @abstractmethod
    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        """Calculate cost for this operation type."""
        ...


class ScrapeCostCalculator(FirecrawlOperationCalculator):
    """Cost calculator for Firecrawl scrape operations."""

    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        cost = pricing["base_cost"] * pages
        if has_pdf:
            cost += pricing["pdf_page_cost"] * pdf_pages
        if stealth_mode:
            cost *= pricing["stealth_multiplier"]
        return cost


class ExtractCostCalculator(FirecrawlOperationCalculator):
    """Cost calculator for Firecrawl extract operations."""

    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,  # noqa: ARG002
        *,
        has_pdf: bool = False,  # noqa: ARG002
        pdf_pages: int = 0,  # noqa: ARG002
        stealth_mode: bool = False,  # noqa: ARG002
    ) -> float:
        return pricing["base_cost_per_token"] * 1000


class SearchCostCalculator(FirecrawlOperationCalculator):
    """Cost calculator for Firecrawl search operations."""

    def calculate(
        self,
        pricing: dict[str, Any],
        pages: int,
        *,
        has_pdf: bool = False,  # noqa: ARG002
        pdf_pages: int = 0,  # noqa: ARG002
        stealth_mode: bool = False,
    ) -> float:
        cost = pricing["base_cost"] * pages
        if stealth_mode:
            cost *= pricing["stealth_multiplier"]
        return cost


FIRECRAWL_OPERATION_CALCULATORS: dict[str, FirecrawlOperationCalculator] = {
    "scrape": ScrapeCostCalculator(),
    "extract": ExtractCostCalculator(),
    "search": SearchCostCalculator(),
}

FIRECRAWL_DEFAULT_COST = 0.005


# =============================================================================
# API Provider Enum
# =============================================================================


class APIProvider(Enum):
    """Supported API providers with their identifiers."""

    OPENROUTER = "openrouter"
    TAVILY = "tavily"
    GOOGLE_PLACES = "google_places"
    WIKIPEDIA = "wikipedia"
    SPOTIFY = "spotify"
    SOUNDCLOUD = "soundcloud"
    FIRECRAWL = "firecrawl"
    EXA = "exa"


# =============================================================================
# Exceptions
# =============================================================================


class CostCalculationError(Exception):
    """Raised when cost calculation fails."""

    pass


# =============================================================================
# Data Classes
# =============================================================================


@dataclass
class APICall:
    """Represents a single API call with cost and metadata."""

    provider: APIProvider
    timestamp: datetime
    cost: float
    metadata: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    success: bool = True
    error_message: str | None = None
    poster_id: str | None = None
    run_id: str | None = None
    stage: str | None = None


# =============================================================================
# CostCalculator - Pure Functions (SRP: Only calculate costs)
# =============================================================================


class CostCalculator:
    """
    Pure cost calculation functions.

    Single Responsibility: Calculate costs without side effects.
    All methods are static - no state, no mutation.
    """

    @staticmethod
    def calculate_openrouter_cost(
        model: str,
        input_tokens: int,
        output_tokens: int,
        images: int = 0,
    ) -> float:
        """
        Calculate cost for OpenRouter API call.

        Uses externalized pricing from src/local_pulse/pipeline/enrichment/pricing.py.
        Add new models by updating pricing.py, not this method (OCP).
        """
        try:
            pricing = get_model_pricing(model)

            input_cost = (input_tokens / 1_000_000) * pricing["input_price_per_million"]
            output_cost = (output_tokens / 1_000_000) * pricing["output_price_per_million"]

            image_cost = 0.0
            if images > 0 and pricing["image_price_per_thousand"] > 0:
                image_cost = (images / 1_000) * pricing["image_price_per_thousand"]

            total_cost = input_cost + output_cost + image_cost

            logger.debug(
                "OpenRouter cost: %s, input=%stok($%.6f), output=%stok($%.6f), images=%s($%.6f), total=$%.6f",
                model,
                input_tokens,
                input_cost,
                output_tokens,
                output_cost,
                images,
                image_cost,
                total_cost,
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate OpenRouter cost: {e}") from e

    @staticmethod
    def calculate_google_places_cost(
        operation: str = "text_search",
        requests: int = 1,
        monthly_usage: int = 0,
    ) -> float:
        """
        Calculate cost for Google Places API calls using tiered pricing.
        """
        try:
            pricing_info = get_places_operation_pricing(operation)

            total_monthly_usage = monthly_usage + requests

            tier_key = GOOGLE_PLACES_DEFAULT_TIER_KEY
            for threshold, key in GOOGLE_PLACES_PRICING_TIERS:
                if total_monthly_usage <= threshold:
                    tier_key = key
                    break

            cost_per_1000 = pricing_info["cost_per_1000"][tier_key]

            total_cost = (requests / 1000) * cost_per_1000

            logger.debug(
                "Google Places cost: %s, requests=%s, tier_rate=$%s/1k, cost=$%.6f",
                operation,
                requests,
                cost_per_1000,
                total_cost,
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Google Places cost: {e}") from e

    @staticmethod
    def calculate_spotify_cost(
        operation: str = "search",  # noqa: ARG004
        requests: int = 1,
        hourly_usage: int = 0,
        *,
        use_extended_quota: bool = False,
    ) -> float:
        """
        Calculate cost for Spotify Web API calls.
        """
        try:
            if requests <= 0:
                return 0.0

            if not use_extended_quota:
                return 0.0

            pricing = SPOTIFY_PRICING["extended_quota"]

            if hourly_usage + requests <= pricing["quota_threshold"]:
                return 0.0

            excess_requests = max(0, (hourly_usage + requests) - pricing["quota_threshold"])
            cost_per_request = pricing["cost_per_1000"] / 1000
            total_cost = excess_requests * cost_per_request

            logger.debug(
                "Spotify cost: %s requests, %s excess, $%.6f",
                requests,
                excess_requests,
                total_cost,
            )

            return total_cost

        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Spotify cost: {e}") from e

    @staticmethod
    def calculate_soundcloud_cost(
        operation: str = "search",  # noqa: ARG004
        requests: int = 1,  # noqa: ARG004
    ) -> float:
        """
        Calculate cost for SoundCloud API calls.

        SoundCloud API usage is currently free for our integration.
        """
        return 0.0

    @staticmethod
    def calculate_firecrawl_cost(
        operation_type: str = "scrape",
        pages: int = 1,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        """
        Calculate Firecrawl API cost.
        """
        try:
            pricing = FIRECRAWL_PRICING.get(operation_type)
            if pricing is None:
                raise CostCalculationError(f"Unknown Firecrawl operation type: {operation_type}")

            calculator = FIRECRAWL_OPERATION_CALCULATORS.get(operation_type)
            if calculator is None:
                raise CostCalculationError(
                    f"No Firecrawl calculator registered for operation type: {operation_type}"
                )

            cost = calculator.calculate(
                pricing,
                pages,
                has_pdf=has_pdf,
                pdf_pages=pdf_pages,
                stealth_mode=stealth_mode,
            )
            return round(cost, 6)
        except CostCalculationError:
            raise
        except Exception as e:
            raise CostCalculationError(f"Failed to calculate Firecrawl cost: {e}") from e
