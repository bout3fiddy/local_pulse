"""
API Pricing Configuration

Purpose:
    Centralized pricing data for all API providers. This module contains ONLY
    data (pricing dictionaries) - no business logic.

Design Principles:
    - OCP: Add new models/providers by adding to dictionaries, not modifying code
    - SRP: Only contains pricing data, calculation logic is in cost_calculator.py
    - Testability: Easy to mock or extend for testing

Usage:
    from apps.pipeline.enrichment.pricing import OPENROUTER_PRICING, get_model_pricing

    # Get pricing for a specific model
    pricing = get_model_pricing("google/gemini-2.5-pro")

    # Add a new model without changing cost_calculator.py:
    OPENROUTER_PRICING["new-provider/new-model"] = {
        "input_price_per_million": 0.5,
        "output_price_per_million": 1.5,
        "image_price_per_thousand": 0.0,
        "context_limit": 128_000,
    }
"""

from typing import Any, TypedDict

# =============================================================================
# Type Definitions
# =============================================================================


class OpenRouterModelPricing(TypedDict):
    """Pricing structure for OpenRouter models."""

    input_price_per_million: float
    output_price_per_million: float
    image_price_per_thousand: float
    context_limit: int


class GooglePlacesTierPricing(TypedDict):
    """Tiered pricing for Google Places operations."""

    free_cap: int
    cost_per_1000: dict[str, float]


class SpotifyTierPricing(TypedDict, total=False):
    """Pricing structure for Spotify tiers."""

    cost_per_request: float
    rate_limits: dict[str, int]
    cost_per_1000: float
    quota_threshold: int


class FirecrawlOperationPricing(TypedDict, total=False):
    """Pricing structure for Firecrawl operations."""

    base_cost: float
    pdf_page_cost: float
    stealth_multiplier: float
    base_cost_per_token: float
    output_multiplier: float


# =============================================================================
# OpenRouter Pricing (per million tokens)
# =============================================================================

OPENROUTER_PRICING: dict[str, OpenRouterModelPricing] = {
    "google/gemini-2.5-pro": {
        "input_price_per_million": 1.25,
        "output_price_per_million": 10.0,
        "image_price_per_thousand": 5.16,
        "context_limit": 1_048_576,
    },
    "google/gemini-2.5-flash-lite": {
        "input_price_per_million": 0.10,
        "output_price_per_million": 0.40,
        "image_price_per_thousand": 0.0,
        "context_limit": 1_048_576,
    },
    "google/gemini-2.5-flash-lite-preview-09-2025": {
        "input_price_per_million": 0.10,
        "output_price_per_million": 0.40,
        "image_price_per_thousand": 0.0,
        "context_limit": 1_048_576,
    },
    # Default fallback pricing for unknown models
    "default": {
        "input_price_per_million": 1.0,
        "output_price_per_million": 3.0,
        "image_price_per_thousand": 2.0,
        "context_limit": 128_000,
    },
}


# =============================================================================
# Google Places Pricing - Pro tier pricing
# =============================================================================

GOOGLE_PLACES_PRICING: dict[str, Any] = {
    "autocomplete_requests_essentials": {
        "free_cap": 10_000,
        "cost_per_1000": {
            "0_to_100k": 2.83,
            "100k_to_500k": 2.27,
            "500k_to_1m": 1.70,
            "1m_to_5m": 0.85,
            "5m_plus": 0.21,
        },
    },
    "text_search_pro": {
        "free_cap": 5000,
        "cost_per_1000": {
            "0_to_100k": 32.00,
            "100k_to_500k": 25.60,
            "500k_to_1m": 19.20,
            "1m_to_5m": 9.60,
            "5m_plus": 2.40,
        },
    },
    "nearby_search_pro": {
        "free_cap": 5000,
        "cost_per_1000": {
            "0_to_100k": 32.00,
            "100k_to_500k": 25.60,
            "500k_to_1m": 19.20,
            "1m_to_5m": 9.60,
            "5m_plus": 2.40,
        },
    },
    "place_details_pro": {
        "free_cap": 5000,
        "cost_per_1000": {
            "0_to_100k": 17.00,
            "100k_to_500k": 13.60,
            "500k_to_1m": 10.20,
            "1m_to_5m": 5.10,
            "5m_plus": 1.28,
        },
    },
    "default_operation": "text_search_pro",
}


# =============================================================================
# Spotify Web API Pricing
# =============================================================================

SPOTIFY_PRICING: dict[str, Any] = {
    "free_tier": {
        "cost_per_request": 0.0,
        "rate_limits": {
            "default": 100,
            "search": 100,
            "artist": 100,
            "albums": 100,
            "tracks": 100,
        },
    },
    "extended_quota": {
        "cost_per_1000": 0.50,
        "quota_threshold": 10000,
    },
    "default_cost_per_request": 0.0,
}


# =============================================================================
# Firecrawl Pricing
# =============================================================================

FIRECRAWL_PRICING: dict[str, FirecrawlOperationPricing] = {
    "scrape": {
        "base_cost": 0.005,
        "pdf_page_cost": 0.001,
        "stealth_multiplier": 4.0,
    },
    "extract": {
        "base_cost_per_token": 0.000002,
        "output_multiplier": 1.5,
    },
    "search": {
        "base_cost": 0.001,
        "stealth_multiplier": 4.0,
    },
}


# =============================================================================
# Helper Functions (OCP: extend models without modifying cost_calculator.py)
# =============================================================================


def get_model_pricing(model: str) -> OpenRouterModelPricing:
    """
    Get pricing for an OpenRouter model, falling back to default if unknown.

    This function enables adding new models by simply updating OPENROUTER_PRICING
    dictionary, without modifying the cost calculation code.

    @param model: Model name (e.g., "google/gemini-2.5-pro")
    @return: Pricing dict with input/output/image prices
    """
    return OPENROUTER_PRICING.get(model, OPENROUTER_PRICING["default"])


def get_places_operation_pricing(operation: str) -> dict[str, Any]:
    """
    Get pricing for a Google Places operation.

    @param operation: Operation type (e.g., "text_search", "place_details")
    @return: Pricing dict with tiered costs
    """
    operation_map = {
        "autocomplete": "autocomplete_requests_essentials",
        "text_search": "text_search_pro",
        "nearby_search": "nearby_search_pro",
        "place_details": "place_details_pro",
        "find_place": "text_search_pro",
    }

    default_op: str = GOOGLE_PLACES_PRICING["default_operation"]
    pricing_key = operation_map.get(operation, default_op)
    return GOOGLE_PLACES_PRICING[pricing_key]


def register_openrouter_model(
    model_name: str,
    input_price_per_million: float,
    output_price_per_million: float,
    image_price_per_thousand: float = 0.0,
    context_limit: int = 128_000,
) -> None:
    """
    Register a new OpenRouter model pricing at runtime.

    This allows adding new models without code changes - just call this function
    during application startup.

    @param model_name: Full model name (e.g., "anthropic/claude-3.5-sonnet")
    @param input_price_per_million: Input token price per million
    @param output_price_per_million: Output token price per million
    @param image_price_per_thousand: Image price per thousand (default: 0.0)
    @param context_limit: Context window size (default: 128_000)
    """
    OPENROUTER_PRICING[model_name] = {
        "input_price_per_million": input_price_per_million,
        "output_price_per_million": output_price_per_million,
        "image_price_per_thousand": image_price_per_thousand,
        "context_limit": context_limit,
    }
