"""Cost tracking collaborator for OpenRouter API calls."""

import logging
from dataclasses import dataclass
from typing import Any, Protocol

from local_pulse.integrations.openrouter.models import ParsedResponse

logger = logging.getLogger(__name__)


class CostTrackerProtocol(Protocol):
    """Protocol for cost tracking (DIP: depend on abstraction)."""

    def calculate_openrouter_cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        images: int = 0,
    ) -> float:
        """Calculate cost for OpenRouter API call."""
        ...

    def track_api_call(
        self,
        provider: Any,
        cost: float,
        metadata: dict[str, Any] | None = None,
        duration_ms: float = 0.0,
        *,
        success: bool = True,
        error_message: str | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> None:
        """Track an API call with its cost."""
        ...


@dataclass(frozen=True)
class CostTrackingSpec:
    """Per-request cost tracking metadata."""

    max_tokens: int | None
    temperature: float
    poster_id: str | None
    run_id: str | None
    stage: str | None
    operation: str
    images: int


class OpenRouterCostTracker:
    """Dedicated collaborator for OpenRouter cost calculation + tracking."""

    def __init__(self, *, model: str, cost_tracker: CostTrackerProtocol) -> None:
        self._model = model
        self._cost_tracker = cost_tracker

    def _resolve_cost(self, *, parsed: ParsedResponse, images: int) -> float:
        if parsed.actual_cost > 0:
            logger.debug("Using actual cost from OpenRouter: $%.6f", parsed.actual_cost)
            return parsed.actual_cost

        calculated_cost = self._cost_tracker.calculate_openrouter_cost(
            model=self._model,
            input_tokens=parsed.input_tokens,
            output_tokens=parsed.output_tokens,
            images=images,
        )
        logger.debug("Calculated cost: $%.6f", calculated_cost)
        return calculated_cost

    def _build_metadata(
        self,
        *,
        parsed: ParsedResponse,
        spec: CostTrackingSpec,
    ) -> dict[str, Any]:
        return {
            "model": self._model,
            "input_tokens": parsed.input_tokens,
            "output_tokens": parsed.output_tokens,
            "max_tokens": spec.max_tokens,
            "temperature": spec.temperature,
            "actual_cost": parsed.actual_cost,
            "generation_id": parsed.generation_id,
            "images": spec.images,
        }

    def track(self, *, parsed: ParsedResponse, spec: CostTrackingSpec) -> None:
        from local_pulse.integrations.extractors.base import ExtractorCostTracker
        from local_pulse.pipeline.metrics.cost_calculator_core import (
            APIProvider,
            CostCalculationError,
        )

        try:
            cost = self._resolve_cost(parsed=parsed, images=spec.images)
        except CostCalculationError as exc:
            logger.error("Failed to calculate cost: %s", exc)
            raise

        tracking_helper = ExtractorCostTracker(
            provider=APIProvider.OPENROUTER,
            cost_tracker=self._cost_tracker,
        )
        tracking_helper.track_api_call(
            operation=spec.operation,
            cost=cost,
            duration_ms=0.0,
            success=True,
            metadata=self._build_metadata(parsed=parsed, spec=spec),
            poster_id=spec.poster_id,
            run_id=spec.run_id,
            stage=spec.stage,
        )
