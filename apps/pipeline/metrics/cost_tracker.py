"""In-memory cost tracking and global tracker access."""

import logging
import threading
from datetime import datetime
from typing import Any

from apps.pipeline.metrics.cost_calculator_core import APICall, APIProvider, CostCalculator
from apps.pipeline.metrics.cost_repository import CostRepository

logger = logging.getLogger(__name__)


class CostTracker:
    """
    Thread-safe in-memory cost tracker.

    Single Responsibility: Track API calls in memory, delegate DB to repository.
    Uses composition for cost calculation and DB persistence.
    """

    def __init__(
        self,
        max_history: int = 1000,
        repository: CostRepository | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._api_calls: list[APICall] = []
        self._max_history = max_history
        self._start_time = datetime.now()
        self._repository = repository or CostRepository()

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
        return CostCalculator.calculate_openrouter_cost(model, input_tokens, output_tokens, images)

    def calculate_google_places_cost(
        self,
        operation: str = "text_search",
        requests: int = 1,
        monthly_usage: int = 0,
    ) -> float:
        return CostCalculator.calculate_google_places_cost(operation, requests, monthly_usage)

    def calculate_spotify_cost(
        self,
        operation: str = "search",
        requests: int = 1,
        hourly_usage: int = 0,
        *,
        use_extended_quota: bool = False,
    ) -> float:
        return CostCalculator.calculate_spotify_cost(
            operation, requests, hourly_usage, use_extended_quota=use_extended_quota
        )

    def calculate_soundcloud_cost(
        self,
        operation: str = "search",
        requests: int = 1,
    ) -> float:
        return CostCalculator.calculate_soundcloud_cost(operation, requests)

    def calculate_firecrawl_cost(
        self,
        operation_type: str = "scrape",
        pages: int = 1,
        *,
        has_pdf: bool = False,
        pdf_pages: int = 0,
        stealth_mode: bool = False,
    ) -> float:
        return CostCalculator.calculate_firecrawl_cost(
            operation_type, pages, has_pdf=has_pdf, pdf_pages=pdf_pages, stealth_mode=stealth_mode
        )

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

            logger.info(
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

            totals: dict[str, Any] = {
                "total_cost": sum(c.cost for c in filtered_calls),
                "total_calls": len(filtered_calls),
                "costs_by_provider": {},
                "calls_by_provider": {},
                "tokens_input_total": 0,
                "tokens_output_total": 0,
                "queries_total": 0,
            }

            for call in filtered_calls:
                provider_key = call.provider.value
                totals["costs_by_provider"][provider_key] = (
                    totals["costs_by_provider"].get(provider_key, 0.0) + call.cost
                )
                totals["calls_by_provider"][provider_key] = (
                    totals["calls_by_provider"].get(provider_key, 0) + 1
                )

                totals["tokens_input_total"] += call.metadata.get("input_tokens", 0)
                totals["tokens_output_total"] += call.metadata.get("output_tokens", 0)
                totals["queries_total"] += call.metadata.get("queries", 0)

            return filtered_calls, totals

    async def flush_to_db(
        self,
        poster_id: str,
        run_id: str,
        stage: str,
        conn: Any,
    ) -> None:
        calls, totals = self.snapshot_by_context(poster_id=poster_id, run_id=run_id)

        if not calls:
            logger.debug(
                "No API calls to flush for poster_id=%s, run_id=%s, stage=%s",
                poster_id,
                run_id,
                stage,
            )
            return

        logger.info(
            "Flushing %s API calls to DB for poster_id=%s, stage=%s",
            len(calls),
            poster_id,
            stage,
        )

        await self._repository.save_api_calls(calls, poster_id, run_id, stage, conn)
        await self._repository.update_poster_costs(poster_id, run_id, totals, conn)

        logger.info(
            "Flushed costs to DB: poster_id=%s, total=$%.6f, calls=%s",
            poster_id,
            totals["total_cost"],
            totals["total_calls"],
        )


_global_cost_tracker: CostTracker | None = None
_tracker_lock = threading.Lock()


def create_cost_tracker(
    *,
    max_history: int = 1000,
    repository: CostRepository | None = None,
) -> CostTracker:
    """Create a tracker instance with optional injected repository."""
    return CostTracker(max_history=max_history, repository=repository)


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
                _global_cost_tracker = create_cost_tracker()

    return _global_cost_tracker
