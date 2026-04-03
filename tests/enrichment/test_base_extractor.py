"""
Tests for BaseAPIExtractor abstract base class.

Purpose:
    Verify that the shared API extractor functionality works correctly:
    - Cost tracking with error handling
    - Duration calculation
    - Operation logging

Testing Strategy:
    Since BaseAPIExtractor is abstract, we create a concrete test implementation
    that can be instantiated and tested. We test observable behavior through
    the public methods.
"""

from unittest.mock import Mock, patch

import pytest

from local_pulse.integrations.extractors.base import (
    CostTrackingContext,
    DEFAULT_API_TIMEOUT_SECONDS,
    BaseAPIExtractor,
    TrackedOperationSpec,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    APIProvider,
    CostCalculationError,
)
from local_pulse.pipeline.metrics.cost_tracker import CostTracker

CUSTOM_TIMEOUT_SECONDS = 60.0
CONTEXT_TRACKED_COST = 0.02
CONTEXT_DURATION_MS = 250.0
EXPECTED_DEFAULT_API_TIMEOUT_SECONDS = 30.0
API_CALLS = 2


class ConcreteTestExtractor(BaseAPIExtractor):
    """Concrete implementation of BaseAPIExtractor for testing purposes."""

    def _validate_config(self) -> None:
        """Minimal implementation - does nothing for testing."""
        pass


class TestBaseAPIExtractorInit:
    """Test BaseAPIExtractor initialization."""

    def test_init_with_defaults(self) -> None:
        """Extractor initializes with provider and timeout."""
        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=DEFAULT_API_TIMEOUT_SECONDS,
        )

        assert extractor.provider == APIProvider.SPOTIFY
        assert extractor.timeout == DEFAULT_API_TIMEOUT_SECONDS
        assert extractor.cost_tracker is not None

    def test_init_with_custom_cost_tracker(self) -> None:
        """Extractor accepts custom cost tracker via dependency injection."""
        custom_tracker = Mock(spec=CostTracker)

        extractor = ConcreteTestExtractor(
            provider=APIProvider.GOOGLE_PLACES,
            timeout=10.0,
            cost_tracker=custom_tracker,
        )

        assert extractor.cost_tracker is custom_tracker

    def test_init_with_custom_timeout(self) -> None:
        """Extractor accepts custom timeout value."""
        extractor = ConcreteTestExtractor(
            provider=APIProvider.OPENROUTER,
            timeout=60.0,
        )

        assert extractor.timeout == CUSTOM_TIMEOUT_SECONDS


class TestTrackAPICall:
    """Test track_api_call method."""

    def test_track_api_call_success(self) -> None:
        """Successful API call is tracked correctly."""
        mock_tracker = Mock(spec=CostTracker)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        extractor.track_api_call(
            operation="search",
            cost=0.001,
            duration_ms=150.0,
            success=True,
            metadata={"query": "test artist"},
            poster_id="poster-123",
            run_id="run-456",
            stage="enrichment",
        )

        mock_tracker.track_api_call.assert_called_once_with(
            provider=APIProvider.SPOTIFY,
            cost=0.001,
            metadata={"operation": "search", "query": "test artist"},
            duration_ms=150.0,
            success=True,
            poster_id="poster-123",
            run_id="run-456",
            stage="enrichment",
        )

    def test_track_api_call_without_metadata(self) -> None:
        """API call tracking works without optional metadata."""
        mock_tracker = Mock(spec=CostTracker)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.GOOGLE_PLACES,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        extractor.track_api_call(
            operation="text_search",
            cost=0.017,
            duration_ms=200.0,
            success=True,
        )

        mock_tracker.track_api_call.assert_called_once_with(
            provider=APIProvider.GOOGLE_PLACES,
            cost=0.017,
            metadata={"operation": "text_search"},
            duration_ms=200.0,
            success=True,
            poster_id=None,
            run_id=None,
            stage=None,
        )

    def test_track_api_call_handles_tracker_errors(self) -> None:
        """Tracker errors are logged but not raised to caller."""
        mock_tracker = Mock(spec=CostTracker)
        mock_tracker.track_api_call.side_effect = CostCalculationError("Tracking failed")

        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        # Should not raise - errors are caught and logged
        extractor.track_api_call(
            operation="search",
            cost=0.001,
            duration_ms=100.0,
            success=True,
        )

        # Verify tracking was attempted
        mock_tracker.track_api_call.assert_called_once()

    def test_track_api_call_handles_attribute_error(self) -> None:
        """AttributeError from tracker is handled gracefully."""
        mock_tracker = Mock(spec=CostTracker)
        mock_tracker.track_api_call.side_effect = AttributeError("Missing attribute")

        extractor = ConcreteTestExtractor(
            provider=APIProvider.OPENROUTER,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        # Should not raise
        extractor.track_api_call(
            operation="completion",
            cost=0.005,
            duration_ms=500.0,
            success=False,
        )

        mock_tracker.track_api_call.assert_called_once()

    def test_track_api_call_failed_operation(self) -> None:
        """Failed API call is tracked with success=False."""
        mock_tracker = Mock(spec=CostTracker)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        extractor.track_api_call(
            operation="get_artist",
            cost=0.0,
            duration_ms=50.0,
            success=False,
        )

        call_kwargs = mock_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["success"] is False


class TestCostTrackingContext:
    def test_cost_tracking_context_stops_timing(self) -> None:
        mock_tracker = Mock(spec=CostTracker)
        mock_calculator = Mock(return_value=0.02)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        with patch("time.time") as mock_time:
            mock_time.side_effect = [1000.0, 1000.25, 1000.5]
            with extractor._cost_tracking_context(
                operation="search",
                cost_calculator=mock_calculator,
                api_calls=1,
                poster_id="poster-1",
                run_id="run-1",
                stage="enrichment",
            ) as context:
                context.stop_timing()
                context.metadata = {"query": "test"}

        assert context.cost == CONTEXT_TRACKED_COST
        mock_calculator.assert_called_once_with(operation="search", requests=1)
        call_kwargs = mock_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["duration_ms"] == CONTEXT_DURATION_MS
        assert call_kwargs["metadata"] == {"operation": "search", "query": "test"}
        assert call_kwargs["poster_id"] == "poster-1"
        assert call_kwargs["run_id"] == "run-1"
        assert call_kwargs["stage"] == "enrichment"

    def test_cost_tracking_context_skips_on_exception(self) -> None:
        mock_tracker = Mock(spec=CostTracker)
        mock_calculator = Mock(return_value=0.01)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        with (
            pytest.raises(ValueError),
            extractor._cost_tracking_context(
                operation="search",
                cost_calculator=mock_calculator,
            ),
        ):
            raise ValueError("boom")

        mock_tracker.track_api_call.assert_not_called()
        mock_calculator.assert_not_called()


class TestDefaultConstants:
    """Test module-level constants."""

    def test_default_api_timeout_seconds(self) -> None:
        """Default timeout constant is set correctly."""
        assert DEFAULT_API_TIMEOUT_SECONDS == EXPECTED_DEFAULT_API_TIMEOUT_SECONDS


class TestTrackedOperationRunner:
    @pytest.mark.asyncio
    async def test_run_tracked_operation_tracks_metadata_and_duration(self) -> None:
        mock_tracker = Mock(spec=CostTracker)
        mock_calculator = Mock(return_value=0.015)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.SPOTIFY,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        async def _operation() -> dict[str, int]:
            return {"count": 3}

        def _set_fixed_response_time(context: CostTrackingContext) -> float:
            context._response_time = 0.25
            return 0.25

        with patch.object(
            CostTrackingContext,
            "stop_timing",
            autospec=True,
            side_effect=_set_fixed_response_time,
        ):
            result, response_time = await extractor._run_tracked_operation(
                spec=TrackedOperationSpec(operation="search", api_calls=1),
                cost_calculator=mock_calculator,
                operation=_operation,
                metadata_factory=lambda payload: {"count": payload["count"]},
            )

        assert result == {"count": 3}
        assert response_time == 0.25
        mock_calculator.assert_called_once_with(operation="search", requests=1)
        call_kwargs = mock_tracker.track_api_call.call_args.kwargs
        assert call_kwargs["metadata"] == {"operation": "search", "count": 3}
        assert call_kwargs["duration_ms"] == 250.0

    @pytest.mark.asyncio
    async def test_run_tracked_operation_uses_dynamic_api_call_count(self) -> None:
        mock_tracker = Mock(spec=CostTracker)
        mock_calculator = Mock(return_value=0.02)
        extractor = ConcreteTestExtractor(
            provider=APIProvider.GOOGLE_PLACES,
            timeout=30.0,
            cost_tracker=mock_tracker,
        )

        async def _operation() -> tuple[dict[str, str], int]:
            return {"id": "x"}, API_CALLS

        await extractor._run_tracked_operation(
            spec=TrackedOperationSpec(operation="artist_details", api_calls=0),
            cost_calculator=mock_calculator,
            operation=_operation,
            api_calls_factory=lambda payload: payload[1],
        )

        mock_calculator.assert_called_once_with(operation="artist_details", requests=API_CALLS)
