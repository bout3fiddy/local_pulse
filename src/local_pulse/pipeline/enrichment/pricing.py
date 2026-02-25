"""
API pricing configuration with typed registries and validated builders.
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


class FirecrawlOperationPricing(TypedDict, total=False):
    """Pricing structure for Firecrawl operations."""

    base_cost: float
    pdf_page_cost: float
    stealth_multiplier: float
    base_cost_per_token: float
    output_multiplier: float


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


def _require_non_empty(value: str, *, field_name: str) -> str:
    if not value.strip():
        raise ValueError(f"{field_name} must be non-empty")
    return value


def _require_non_negative(value: float, *, field_name: str) -> float:
    if value < 0:
        raise ValueError(f"{field_name} must be >= 0")
    return value


def _require_positive(value: int, *, field_name: str) -> int:
    if value <= 0:
        raise ValueError(f"{field_name} must be > 0")
    return value


def build_openrouter_model_pricing(
    *,
    input_price_per_million: float,
    output_price_per_million: float,
    image_price_per_thousand: float = 0.0,
    context_limit: int = 128_000,
) -> OpenRouterModelPricing:
    return {
        "input_price_per_million": _require_non_negative(
            input_price_per_million, field_name="input_price_per_million"
        ),
        "output_price_per_million": _require_non_negative(
            output_price_per_million, field_name="output_price_per_million"
        ),
        "image_price_per_thousand": _require_non_negative(
            image_price_per_thousand, field_name="image_price_per_thousand"
        ),
        "context_limit": _require_positive(context_limit, field_name="context_limit"),
    }


def build_google_places_tier_costs(
    *,
    tier_0_to_100k: float,
    tier_100k_to_500k: float,
    tier_500k_to_1m: float,
    tier_1m_to_5m: float,
    tier_5m_plus: float,
) -> GooglePlacesCostPer1000:
    return {
        "0_to_100k": _require_non_negative(tier_0_to_100k, field_name="tier_0_to_100k"),
        "100k_to_500k": _require_non_negative(tier_100k_to_500k, field_name="tier_100k_to_500k"),
        "500k_to_1m": _require_non_negative(tier_500k_to_1m, field_name="tier_500k_to_1m"),
        "1m_to_5m": _require_non_negative(tier_1m_to_5m, field_name="tier_1m_to_5m"),
        "5m_plus": _require_non_negative(tier_5m_plus, field_name="tier_5m_plus"),
    }


def build_google_places_tier_pricing(
    *,
    free_cap: int,
    cost_per_1000: GooglePlacesCostPer1000,
) -> GooglePlacesTierPricing:
    normalized_free_cap = int(_require_non_negative(float(free_cap), field_name="free_cap"))
    return {
        "free_cap": normalized_free_cap,
        "cost_per_1000": cost_per_1000,
    }


def build_spotify_rate_limits(
    *,
    default: int,
    search: int,
    artist: int,
    albums: int,
    tracks: int,
) -> SpotifyRateLimits:
    return {
        "default": _require_positive(default, field_name="default"),
        "search": _require_positive(search, field_name="search"),
        "artist": _require_positive(artist, field_name="artist"),
        "albums": _require_positive(albums, field_name="albums"),
        "tracks": _require_positive(tracks, field_name="tracks"),
    }


def build_spotify_pricing_registry(
    *,
    free_tier_cost_per_request: float,
    free_tier_rate_limits: SpotifyRateLimits,
    extended_quota_cost_per_1000: float,
    extended_quota_threshold: int,
    default_cost_per_request: float,
) -> SpotifyPricingRegistry:
    return {
        "free_tier": {
            "cost_per_request": _require_non_negative(
                free_tier_cost_per_request, field_name="free_tier_cost_per_request"
            ),
            "rate_limits": free_tier_rate_limits,
        },
        "extended_quota": {
            "cost_per_1000": _require_non_negative(
                extended_quota_cost_per_1000, field_name="extended_quota_cost_per_1000"
            ),
            "quota_threshold": _require_positive(
                extended_quota_threshold, field_name="extended_quota_threshold"
            ),
        },
        "default_cost_per_request": _require_non_negative(
            default_cost_per_request, field_name="default_cost_per_request"
        ),
    }


def _build_firecrawl_operation_pricing(
    *,
    base_cost: float | None = None,
    pdf_page_cost: float | None = None,
    stealth_multiplier: float | None = None,
    base_cost_per_token: float | None = None,
    output_multiplier: float | None = None,
) -> FirecrawlOperationPricing:
    pricing: FirecrawlOperationPricing = {}
    if base_cost is not None:
        pricing["base_cost"] = _require_non_negative(base_cost, field_name="base_cost")
    if pdf_page_cost is not None:
        pricing["pdf_page_cost"] = _require_non_negative(pdf_page_cost, field_name="pdf_page_cost")
    if stealth_multiplier is not None:
        pricing["stealth_multiplier"] = _require_non_negative(
            stealth_multiplier, field_name="stealth_multiplier"
        )
    if base_cost_per_token is not None:
        pricing["base_cost_per_token"] = _require_non_negative(
            base_cost_per_token, field_name="base_cost_per_token"
        )
    if output_multiplier is not None:
        pricing["output_multiplier"] = _require_non_negative(
            output_multiplier, field_name="output_multiplier"
        )
    return pricing


# =============================================================================
# OpenRouter Pricing (per million tokens)
# =============================================================================

OPENROUTER_PRICING: dict[str, OpenRouterModelPricing] = {
    "google/gemini-2.5-pro": build_openrouter_model_pricing(
        input_price_per_million=1.25,
        output_price_per_million=10.0,
        image_price_per_thousand=5.16,
        context_limit=1_048_576,
    ),
    "google/gemini-2.5-flash-lite": build_openrouter_model_pricing(
        input_price_per_million=0.10,
        output_price_per_million=0.40,
        image_price_per_thousand=0.0,
        context_limit=1_048_576,
    ),
    "google/gemini-2.5-flash-lite-preview-09-2025": build_openrouter_model_pricing(
        input_price_per_million=0.10,
        output_price_per_million=0.40,
        image_price_per_thousand=0.0,
        context_limit=1_048_576,
    ),
    # Default fallback pricing for unknown models
    "default": build_openrouter_model_pricing(
        input_price_per_million=1.0,
        output_price_per_million=3.0,
        image_price_per_thousand=2.0,
        context_limit=128_000,
    ),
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
GOOGLE_PLACES_PRICING_REGISTRY: dict[GooglePlacesOperationKey, GooglePlacesTierPricing] = {}

_GOOGLE_PLACES_SEARCH_PRO_TIERS = build_google_places_tier_costs(
    tier_0_to_100k=32.00,
    tier_100k_to_500k=25.60,
    tier_500k_to_1m=19.20,
    tier_1m_to_5m=9.60,
    tier_5m_plus=2.40,
)
_GOOGLE_PLACES_DETAILS_PRO_TIERS = build_google_places_tier_costs(
    tier_0_to_100k=17.00,
    tier_100k_to_500k=13.60,
    tier_500k_to_1m=10.20,
    tier_1m_to_5m=5.10,
    tier_5m_plus=1.28,
)
_GOOGLE_PLACES_AUTOCOMPLETE_TIERS = build_google_places_tier_costs(
    tier_0_to_100k=2.83,
    tier_100k_to_500k=2.27,
    tier_500k_to_1m=1.70,
    tier_1m_to_5m=0.85,
    tier_5m_plus=0.21,
)


def _register_google_places_pricing(
    operation: GooglePlacesOperationKey,
    pricing: GooglePlacesTierPricing,
) -> None:
    if operation in GOOGLE_PLACES_PRICING_REGISTRY:
        raise ValueError(f"Google Places pricing already registered: {operation}")
    GOOGLE_PLACES_PRICING_REGISTRY[operation] = pricing


_register_google_places_pricing(
    "autocomplete_requests_essentials",
    build_google_places_tier_pricing(
        free_cap=10_000,
        cost_per_1000=_GOOGLE_PLACES_AUTOCOMPLETE_TIERS,
    ),
)
_register_google_places_pricing(
    "text_search_pro",
    build_google_places_tier_pricing(
        free_cap=5000,
        cost_per_1000=_GOOGLE_PLACES_SEARCH_PRO_TIERS,
    ),
)
_register_google_places_pricing(
    "nearby_search_pro",
    build_google_places_tier_pricing(
        free_cap=5000,
        cost_per_1000=_GOOGLE_PLACES_SEARCH_PRO_TIERS,
    ),
)
_register_google_places_pricing(
    "place_details_pro",
    build_google_places_tier_pricing(
        free_cap=5000,
        cost_per_1000=_GOOGLE_PLACES_DETAILS_PRO_TIERS,
    ),
)

# Backward-compatible view kept for legacy imports.
GOOGLE_PLACES_PRICING: dict[str, GooglePlacesTierPricing | GooglePlacesOperationKey] = {
    **GOOGLE_PLACES_PRICING_REGISTRY,
    "default_operation": GOOGLE_PLACES_DEFAULT_OPERATION,
}


# =============================================================================
# Spotify Web API Pricing
# =============================================================================

SPOTIFY_PRICING: SpotifyPricingRegistry = build_spotify_pricing_registry(
    free_tier_cost_per_request=0.0,
    free_tier_rate_limits=build_spotify_rate_limits(
        default=100,
        search=100,
        artist=100,
        albums=100,
        tracks=100,
    ),
    extended_quota_cost_per_1000=0.50,
    extended_quota_threshold=10_000,
    default_cost_per_request=0.0,
)


# =============================================================================
# Firecrawl Pricing
# =============================================================================

FIRECRAWL_PRICING: dict[str, FirecrawlOperationPricing] = {
    "scrape": _build_firecrawl_operation_pricing(
        base_cost=0.005,
        pdf_page_cost=0.001,
        stealth_multiplier=4.0,
    ),
    "extract": _build_firecrawl_operation_pricing(
        base_cost_per_token=0.000002,
        output_multiplier=1.5,
    ),
    "search": _build_firecrawl_operation_pricing(
        base_cost=0.001,
        stealth_multiplier=4.0,
    ),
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


def get_places_operation_pricing(operation: str) -> GooglePlacesTierPricing:
    """
    Get pricing for a Google Places operation.

    @param operation: Operation type (e.g., "text_search", "place_details")
    @return: Pricing dict with tiered costs
    """
    pricing_key = GOOGLE_PLACES_OPERATION_ALIASES.get(operation, GOOGLE_PLACES_DEFAULT_OPERATION)
    return GOOGLE_PLACES_PRICING_REGISTRY[pricing_key]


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
    normalized_name = _require_non_empty(model_name, field_name="model_name")
    OPENROUTER_PRICING[normalized_name] = build_openrouter_model_pricing(
        input_price_per_million=input_price_per_million,
        output_price_per_million=output_price_per_million,
        image_price_per_thousand=image_price_per_thousand,
        context_limit=context_limit,
    )
