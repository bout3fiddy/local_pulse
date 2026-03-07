"""Tests for the extracted OpenRouter cost tracking module."""

from unittest.mock import MagicMock

from local_pulse.integrations.openrouter.cost_tracking import (
    CostTrackingSpec,
    OpenRouterCostTracker,
)
from local_pulse.integrations.openrouter.models import ParsedResponse


def _parsed(
    *,
    actual_cost: float = 0.0,
    input_tokens: int = 100,
    output_tokens: int = 50,
) -> ParsedResponse:
    return ParsedResponse(
        content="test",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        actual_cost=actual_cost,
        generation_id="gen-1",
    )


def _spec(*, operation: str = "generate_text", images: int = 0) -> CostTrackingSpec:
    return CostTrackingSpec(
        max_tokens=100,
        temperature=0.7,
        poster_id="poster-1",
        run_id="run-1",
        stage="deep_enrichment",
        operation=operation,
        images=images,
    )


class TestOpenRouterCostTracker:
    def test_resolve_cost_prefers_actual_cost(self) -> None:
        cost_tracker_mock = MagicMock()
        tracker = OpenRouterCostTracker(model="test-model", cost_tracker=cost_tracker_mock)

        cost = tracker._resolve_cost(parsed=_parsed(actual_cost=0.005), images=0)

        assert cost == 0.005
        cost_tracker_mock.calculate_openrouter_cost.assert_not_called()

    def test_resolve_cost_calculates_when_actual_is_zero(self) -> None:
        cost_tracker_mock = MagicMock()
        cost_tracker_mock.calculate_openrouter_cost.return_value = 0.003

        tracker = OpenRouterCostTracker(model="test-model", cost_tracker=cost_tracker_mock)

        cost = tracker._resolve_cost(parsed=_parsed(actual_cost=0.0), images=1)

        assert cost == 0.003
        cost_tracker_mock.calculate_openrouter_cost.assert_called_once_with(
            model="test-model",
            input_tokens=100,
            output_tokens=50,
            images=1,
        )

    def test_build_metadata_includes_all_fields(self) -> None:
        tracker = OpenRouterCostTracker(model="m1", cost_tracker=MagicMock())
        spec = _spec(operation="multimodal_vision", images=1)

        metadata = tracker._build_metadata(
            parsed=_parsed(actual_cost=0.01),
            spec=spec,
        )

        assert metadata["model"] == "m1"
        assert metadata["input_tokens"] == 100
        assert metadata["output_tokens"] == 50
        assert metadata["images"] == 1
        assert metadata["actual_cost"] == 0.01
        assert metadata["generation_id"] == "gen-1"
        assert metadata["max_tokens"] == 100
        assert metadata["temperature"] == 0.7


class TestCostTrackingSpec:
    def test_spec_is_frozen(self) -> None:
        spec = _spec()
        assert spec.operation == "generate_text"
        assert spec.images == 0
        assert spec.poster_id == "poster-1"
