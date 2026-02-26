"""
Tests for pricing module.

Covers helper functions for retrieving pricing configurations:
- get_model_pricing: OpenRouter model pricing lookup with fallback
- get_places_operation_pricing: Google Places operation pricing lookup
- register_openrouter_model: Runtime model registration
"""

import pytest

from local_pulse.pipeline.enrichment.pricing import (
    GOOGLE_PLACES_PRICING,
    GOOGLE_PLACES_PRICING_REGISTRY,
    OPENROUTER_PRICING,
    build_google_places_tier_costs,
    build_google_places_tier_pricing,
    get_model_pricing,
    get_places_operation_pricing,
    register_openrouter_model,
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

    def test_compat_pricing_view_contains_default_operation(self) -> None:
        """Legacy pricing map keeps default_operation key for compatibility."""
        assert GOOGLE_PLACES_PRICING["default_operation"] == "text_search_pro"

    def test_shared_search_tier_template_is_reused(self) -> None:
        """text_search and nearby_search stay aligned through one tier template."""
        text_search = GOOGLE_PLACES_PRICING_REGISTRY["text_search_pro"]
        nearby_search = GOOGLE_PLACES_PRICING_REGISTRY["nearby_search_pro"]
        assert text_search["cost_per_1000"] == nearby_search["cost_per_1000"]


class TestRegisterOpenrouterModel:
    """Tests for register_openrouter_model function."""

    def test_adds_new_model_to_pricing(self) -> None:
        """Runtime registration adds new model to OPENROUTER_PRICING."""
        model_name = "test-provider/test-model-123"

        # Ensure model doesn't exist initially
        assert model_name not in OPENROUTER_PRICING

        register_openrouter_model(
            model_name=model_name,
            input_price_per_million=2.5,
            output_price_per_million=7.5,
            image_price_per_thousand=3.0,
            context_limit=200_000,
        )

        # Model should now exist with correct pricing
        assert model_name in OPENROUTER_PRICING
        pricing = OPENROUTER_PRICING[model_name]
        assert pricing["input_price_per_million"] == 2.5
        assert pricing["output_price_per_million"] == 7.5
        assert pricing["image_price_per_thousand"] == 3.0
        assert pricing["context_limit"] == 200_000

        # Clean up - remove the test model
        del OPENROUTER_PRICING[model_name]

    def test_registered_model_retrievable_via_get_model_pricing(self) -> None:
        """Registered model can be retrieved via get_model_pricing."""
        model_name = "test-provider/another-test-model"

        register_openrouter_model(
            model_name=model_name,
            input_price_per_million=0.5,
            output_price_per_million=1.5,
        )

        pricing = get_model_pricing(model_name)
        assert pricing["input_price_per_million"] == 0.5
        assert pricing["output_price_per_million"] == 1.5

        # Clean up
        del OPENROUTER_PRICING[model_name]

    def test_default_values_for_optional_params(self) -> None:
        """Optional parameters use default values when not provided."""
        model_name = "test-provider/defaults-test-model"

        register_openrouter_model(
            model_name=model_name,
            input_price_per_million=1.0,
            output_price_per_million=2.0,
            # image_price_per_thousand and context_limit use defaults
        )

        pricing = OPENROUTER_PRICING[model_name]
        assert pricing["image_price_per_thousand"] == 0.0  # default
        assert pricing["context_limit"] == 128_000  # default

        # Clean up
        del OPENROUTER_PRICING[model_name]

    def test_overwrites_existing_model(self) -> None:
        """Registering an existing model overwrites its pricing."""
        model_name = "test-provider/overwrite-test-model"

        # First registration
        register_openrouter_model(
            model_name=model_name,
            input_price_per_million=1.0,
            output_price_per_million=2.0,
        )

        # Overwrite with new pricing
        register_openrouter_model(
            model_name=model_name,
            input_price_per_million=5.0,
            output_price_per_million=10.0,
        )

        pricing = OPENROUTER_PRICING[model_name]
        assert pricing["input_price_per_million"] == 5.0
        assert pricing["output_price_per_million"] == 10.0

        # Clean up
        del OPENROUTER_PRICING[model_name]

    def test_rejects_blank_model_name(self) -> None:
        """Model name must be a non-empty string."""
        with pytest.raises(ValueError, match="model_name"):
            register_openrouter_model(
                model_name=" ",
                input_price_per_million=1.0,
                output_price_per_million=2.0,
            )

    def test_rejects_negative_prices(self) -> None:
        """Model pricing values must be non-negative."""
        with pytest.raises(ValueError, match="input_price_per_million"):
            register_openrouter_model(
                model_name="test-provider/invalid-model",
                input_price_per_million=-1.0,
                output_price_per_million=2.0,
            )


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
