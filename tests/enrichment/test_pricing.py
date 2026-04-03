"""
Tests for pricing module.

Covers helper functions for retrieving pricing configurations:
- get_model_pricing: OpenRouter model pricing lookup with fallback
- get_places_operation_pricing: Google Places operation pricing lookup
"""

import pytest

from local_pulse.pipeline.enrichment.pricing import (
    GOOGLE_PLACES_DEFAULT_OPERATION,
    GOOGLE_PLACES_PRICING_REGISTRY,
    OPENROUTER_PRICING,
    build_google_places_tier_costs,
    build_google_places_tier_pricing,
    get_model_pricing,
    get_places_operation_pricing,
)


class TestGetModelPricing:
    """Tests for get_model_pricing function."""

    def test_known_model_returns_correct_pricing(self) -> None:
        """Known model returns its specific pricing configuration."""
        pricing = get_model_pricing("google/gemini-2.5-pro")

        assert pricing["input_price_per_million"] == 1.25
        assert pricing["output_price_per_million"] == 10.0
        assert pricing["image_price_per_thousand"] == 5.16
        assert pricing["context_limit"] == 1_048_576

    def test_another_known_model_returns_correct_pricing(self) -> None:
        """Different known model returns its specific pricing."""
        pricing = get_model_pricing("google/gemini-2.5-flash-lite")

        assert pricing["input_price_per_million"] == 0.10
        assert pricing["output_price_per_million"] == 0.40
        assert pricing["image_price_per_thousand"] == 0.0
        assert pricing["context_limit"] == 1_048_576

    def test_unknown_model_falls_back_to_default(self) -> None:
        """Unknown model returns default pricing configuration."""
        pricing = get_model_pricing("unknown/nonexistent-model")

        # Should match the "default" entry in OPENROUTER_PRICING
        assert pricing == OPENROUTER_PRICING["default"]
        assert pricing["input_price_per_million"] == 1.0
        assert pricing["output_price_per_million"] == 3.0
        assert pricing["image_price_per_thousand"] == 2.0
        assert pricing["context_limit"] == 128_000

    def test_empty_model_name_falls_back_to_default(self) -> None:
        """Empty model name returns default pricing."""
        pricing = get_model_pricing("")

        assert pricing == OPENROUTER_PRICING["default"]


class TestGetPlacesOperationPricing:
    """Tests for get_places_operation_pricing function."""

    def test_text_search_returns_correct_tier(self) -> None:
        """text_search operation returns text_search_pro pricing."""
        pricing = get_places_operation_pricing("text_search")

        assert pricing["free_cap"] == 5000
        assert pricing["cost_per_1000"]["0_to_100k"] == 32.00
        assert pricing["cost_per_1000"]["100k_to_500k"] == 25.60

    def test_nearby_search_returns_correct_tier(self) -> None:
        """nearby_search operation returns nearby_search_pro pricing."""
        pricing = get_places_operation_pricing("nearby_search")

        assert pricing["free_cap"] == 5000
        assert pricing["cost_per_1000"]["0_to_100k"] == 32.00

    def test_place_details_returns_correct_tier(self) -> None:
        """place_details operation returns place_details_pro pricing."""
        pricing = get_places_operation_pricing("place_details")

        assert pricing["free_cap"] == 5000
        assert pricing["cost_per_1000"]["0_to_100k"] == 17.00
        assert pricing["cost_per_1000"]["100k_to_500k"] == 13.60

    def test_autocomplete_returns_correct_tier(self) -> None:
        """autocomplete operation returns autocomplete_requests_essentials pricing."""
        pricing = get_places_operation_pricing("autocomplete")

        assert pricing["free_cap"] == 10_000
        assert pricing["cost_per_1000"]["0_to_100k"] == 2.83

    def test_find_place_maps_to_text_search(self) -> None:
        """find_place operation maps to text_search_pro pricing."""
        pricing = get_places_operation_pricing("find_place")
        text_search_pricing = get_places_operation_pricing("text_search")

        assert pricing == text_search_pricing

    def test_unknown_operation_uses_default(self) -> None:
        """Unknown operation uses default_operation (text_search_pro)."""
        pricing = get_places_operation_pricing("unknown_operation")
        default_pricing = get_places_operation_pricing("text_search")

        assert pricing == default_pricing

    def test_empty_operation_uses_default(self) -> None:
        """Empty operation string uses default pricing."""
        pricing = get_places_operation_pricing("")
        default_pricing = get_places_operation_pricing("text_search")

        assert pricing == default_pricing

    def test_default_operation_is_text_search_pro(self) -> None:
        """Default operation constant points to text_search_pro."""
        assert GOOGLE_PLACES_DEFAULT_OPERATION == "text_search_pro"


    def test_shared_search_tier_template_is_reused(self) -> None:
        """text_search and nearby_search stay aligned through one tier template."""
        text_search = GOOGLE_PLACES_PRICING_REGISTRY["text_search_pro"]
        nearby_search = GOOGLE_PLACES_PRICING_REGISTRY["nearby_search_pro"]
        assert text_search["cost_per_1000"] == nearby_search["cost_per_1000"]


class TestGooglePlacesTierBuilders:
    """Tests for typed Google Places tier templates."""

    def test_build_google_places_tier_pricing_rejects_negative_cap(self) -> None:
        """free_cap must be zero or greater."""
        tier_costs = build_google_places_tier_costs(
            tier_0_to_100k=1.0,
            tier_100k_to_500k=1.0,
            tier_500k_to_1m=1.0,
            tier_1m_to_5m=1.0,
            tier_5m_plus=1.0,
        )
        with pytest.raises(ValueError, match="free_cap"):
            build_google_places_tier_pricing(
                free_cap=-1,
                cost_per_1000=tier_costs,
            )
