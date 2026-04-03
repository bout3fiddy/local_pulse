"""Tests for cost tracking logic inlined into OpenRouterClient."""

from unittest.mock import MagicMock, patch

from local_pulse.integrations.openrouter.client import OpenRouterClient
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


def _make_client() -> OpenRouterClient:
    mock_tracker = MagicMock()
    mock_tracker.calculate_openrouter_cost.return_value = 0.003
    return OpenRouterClient(
        api_key="test-key",
        model="test-model",
        cost_tracker=mock_tracker,
    )


class TestCostTrackingInClient:
    def test_resolve_cost_prefers_actual_cost(self) -> None:
        client = _make_client()

        client._track_cost_common(
            _parsed(actual_cost=0.005),
            100, 0.7, "poster-1", "run-1", "deep_enrichment",
            operation="generate_text", images=0,
        )

        # Should NOT have called calculate because actual_cost > 0
        client.cost_tracker.calculate_openrouter_cost.assert_not_called()
        # Should have tracked with the actual cost
        call_kwargs = client.cost_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["cost"] == 0.005

    def test_resolve_cost_calculates_when_actual_is_zero(self) -> None:
        client = _make_client()

        client._track_cost_common(
            _parsed(actual_cost=0.0),
            100, 0.7, "poster-1", "run-1", "deep_enrichment",
            operation="generate_text", images=1,
        )

        client.cost_tracker.calculate_openrouter_cost.assert_called_once_with(
            model="test-model",
            input_tokens=100,
            output_tokens=50,
            images=1,
        )
        call_kwargs = client.cost_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["cost"] == 0.003

    def test_metadata_includes_all_fields(self) -> None:
        client = _make_client()

        client._track_cost_common(
            _parsed(actual_cost=0.01),
            100, 0.7, "poster-1", "run-1", "deep_enrichment",
            operation="multimodal_vision", images=1,
        )

        call_kwargs = client.cost_tracker.track_api_call.call_args.kwargs
        metadata = call_kwargs["metadata"]
        assert metadata["model"] == "test-model"
        assert metadata["input_tokens"] == 100
        assert metadata["output_tokens"] == 50
        assert metadata["images"] == 1
        assert metadata["actual_cost"] == 0.01
        assert metadata["generation_id"] == "gen-1"
        assert metadata["max_tokens"] == 100
        assert metadata["temperature"] == 0.7

    def test_track_passes_poster_and_run_ids(self) -> None:
        client = _make_client()

        client._track_cost_common(
            _parsed(),
            100, 0.7, "poster-1", "run-1", "deep_enrichment",
            operation="generate_text", images=0,
        )

        call_kwargs = client.cost_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["poster_id"] == "poster-1"
        assert call_kwargs["run_id"] == "run-1"
        assert call_kwargs["stage"] == "deep_enrichment"
