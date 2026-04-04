"""In-memory cost tracking and global tracker access."""

import logging
import threading
from datetime import datetime
from typing import Any

from local_pulse.pipeline.metrics.cost_calculator_core import (
    APICall,
    APIProvider,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    calculate_google_places_cost as _calculate_google_places_cost,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    calculate_openrouter_cost as _calculate_openrouter_cost,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    calculate_soundcloud_cost as _calculate_soundcloud_cost,
)
from local_pulse.pipeline.metrics.cost_calculator_core import (
    calculate_spotify_cost as _calculate_spotify_cost,
)
from local_pulse.pipeline.metrics.cost_totals import CostTotals

logger = logging.getLogger(__name__)


class CostTracker:
    """
    Thread-safe in-memory cost tracker.

    Single Responsibility: Track API calls in memory and expose aggregate snapshots.
    """

    def __init__(self, max_history: int = 1000) -> None:
        self._lock = threading.Lock()
        self._api_calls: list[APICall] = []
        self._max_history = max_history

        self._session_costs: dict[APIProvider, float] = dict.fromkeys(APIProvider, 0.0)
        self._session_calls: dict[APIProvider, int] = dict.fromkeys(APIProvider, 0)

        logger.info("Cost tracker initialized with max history: %s", max_history)

    def calculate_openrouter_cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        images: int = 0,
    ) -> float:
        return _calculate_openrouter_cost(model, input_tokens, output_tokens, images)

    def calculate_google_places_cost(
        self,
        operation: str = "text_search",
        requests: int = 1,
        monthly_usage: int = 0,
    ) -> float:
        return _calculate_google_places_cost(operation, requests, monthly_usage)

    def calculate_spotify_cost(
        self,
        requests: int = 1,
        hourly_usage: int = 0,
        *,
        use_extended_quota: bool = False,
    ) -> float:
        return _calculate_spotify_cost(
            requests, hourly_usage, use_extended_quota=use_extended_quota
        )

    def calculate_soundcloud_cost(
        self,
        **kwargs: Any,
    ) -> float:
        return _calculate_soundcloud_cost(**kwargs)

    def track_api_call(
        self,
        provider: APIProvider,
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
        with self._lock:
            api_call = APICall(
                provider=provider,
                timestamp=datetime.now(),
                cost=cost,
                metadata=metadata or {},
                duration_ms=duration_ms,
                success=success,
                error_message=error_message,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            self._api_calls.append(api_call)

            if len(self._api_calls) > self._max_history:
                self._api_calls = self._api_calls[-self._max_history :]

            self._session_costs[provider] += cost
            self._session_calls[provider] += 1

            logger.debug(
                "API call tracked: %s, cost=$%.6f, success=%s, duration=%.1fms",
                provider.value,
                cost,
                success,
                duration_ms,
            )

    def snapshot_by_context(
        self,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> tuple[list[APICall], dict[str, Any]]:
        with self._lock:
            # Snapshot the list under lock so downstream filtering is stable.
            filtered_calls = list(self._api_calls)

            if poster_id:
                filtered_calls = [c for c in filtered_calls if c.poster_id == poster_id]
            if run_id:
                filtered_calls = [c for c in filtered_calls if c.run_id == run_id]
            if stage:
                filtered_calls = [c for c in filtered_calls if c.stage == stage]

            totals = CostTotals.from_calls(filtered_calls)
            return filtered_calls, totals.as_dict()


_global_cost_tracker: CostTracker | None = None
_tracker_lock = threading.Lock()


def set_global_cost_tracker(tracker: CostTracker | None) -> None:
    """Override global tracker instance (useful in tests)."""
    global _global_cost_tracker
    with _tracker_lock:
        _global_cost_tracker = tracker


def get_global_cost_tracker() -> CostTracker:
    """Get or create global cost tracker instance (thread-safe singleton)."""
    global _global_cost_tracker

    if _global_cost_tracker is None:
        with _tracker_lock:
            if _global_cost_tracker is None:
                _global_cost_tracker = CostTracker()

    return _global_cost_tracker
