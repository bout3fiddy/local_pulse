"""
API pricing configuration with typed registries.
"""

from __future__ import annotations

from typing import Literal, TypedDict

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
    cost_per_1000: GooglePlacesCostPer1000


class SpotifyTierPricing(TypedDict, total=False):
    """Pricing structure for Spotify tiers."""

    cost_per_request: float
    rate_limits: dict[str, int]
    cost_per_1000: float
    quota_threshold: int


GooglePlacesCostPer1000 = TypedDict(
    "GooglePlacesCostPer1000",
    {
        "0_to_100k": float,
        "100k_to_500k": float,
        "500k_to_1m": float,
        "1m_to_5m": float,
        "5m_plus": float,
    },
)

GooglePlacesOperationKey = Literal[
    "autocomplete_requests_essentials",
    "text_search_pro",
    "nearby_search_pro",
    "place_details_pro",
]


class SpotifyRateLimits(TypedDict):
    default: int
    search: int
    artist: int
    albums: int
    tracks: int


class SpotifyFreeTierPricing(TypedDict):
    cost_per_request: float
    rate_limits: SpotifyRateLimits


class SpotifyExtendedQuotaPricing(TypedDict):
    cost_per_1000: float
    quota_threshold: int


class SpotifyPricingRegistry(TypedDict):
    free_tier: SpotifyFreeTierPricing
    extended_quota: SpotifyExtendedQuotaPricing
    default_cost_per_request: float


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

GOOGLE_PLACES_OPERATION_ALIASES: dict[str, GooglePlacesOperationKey] = {
    "autocomplete": "autocomplete_requests_essentials",
    "text_search": "text_search_pro",
    "nearby_search": "nearby_search_pro",
    "place_details": "place_details_pro",
    "find_place": "text_search_pro",
}
GOOGLE_PLACES_DEFAULT_OPERATION: GooglePlacesOperationKey = "text_search_pro"

_GOOGLE_PLACES_SEARCH_PRO_TIERS: GooglePlacesCostPer1000 = {
    "0_to_100k": 32.00,
    "100k_to_500k": 25.60,
    "500k_to_1m": 19.20,
    "1m_to_5m": 9.60,
    "5m_plus": 2.40,
}
_GOOGLE_PLACES_DETAILS_PRO_TIERS: GooglePlacesCostPer1000 = {
    "0_to_100k": 17.00,
    "100k_to_500k": 13.60,
    "500k_to_1m": 10.20,
    "1m_to_5m": 5.10,
    "5m_plus": 1.28,
}
_GOOGLE_PLACES_AUTOCOMPLETE_TIERS: GooglePlacesCostPer1000 = {
    "0_to_100k": 2.83,
    "100k_to_500k": 2.27,
    "500k_to_1m": 1.70,
    "1m_to_5m": 0.85,
    "5m_plus": 0.21,
}

GOOGLE_PLACES_PRICING_REGISTRY: dict[GooglePlacesOperationKey, GooglePlacesTierPricing] = {
    "autocomplete_requests_essentials": {
        "free_cap": 10_000,
        "cost_per_1000": _GOOGLE_PLACES_AUTOCOMPLETE_TIERS,
    },
    "text_search_pro": {
        "free_cap": 5000,
        "cost_per_1000": _GOOGLE_PLACES_SEARCH_PRO_TIERS,
    },
    "nearby_search_pro": {
        "free_cap": 5000,
        "cost_per_1000": _GOOGLE_PLACES_SEARCH_PRO_TIERS,
    },
    "place_details_pro": {
        "free_cap": 5000,
        "cost_per_1000": _GOOGLE_PLACES_DETAILS_PRO_TIERS,
    },
}


# =============================================================================
# Spotify Web API Pricing
# =============================================================================

SPOTIFY_PRICING: SpotifyPricingRegistry = {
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
        "quota_threshold": 10_000,
    },
    "default_cost_per_request": 0.0,
}


# =============================================================================
# Helper Functions
# =============================================================================


def get_model_pricing(model: str) -> OpenRouterModelPricing:
    """
    Get pricing for an OpenRouter model, falling back to default if unknown.

    @param model: Model name (e.g., "google/gemini-2.5-pro")
    @return: Pricing dict with input/output/image prices
    """
    return OPENROUTER_PRICING.get(model, OPENROUTER_PRICING["default"])


def get_places_operation_pricing(operation: str) -> GooglePlacesTierPricing:
    """
    Get pricing for a Google Places operation.

    @param operation: Operation type (e.g., "text_search", "place_details")
    @return: Pricing dict with tiered costs
    """
    pricing_key = GOOGLE_PLACES_OPERATION_ALIASES.get(operation, GOOGLE_PLACES_DEFAULT_OPERATION)
    return GOOGLE_PLACES_PRICING_REGISTRY[pricing_key]
