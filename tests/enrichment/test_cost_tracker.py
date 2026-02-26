"""Focused regression tests for cost tracker global state and snapshots."""

from local_pulse.pipeline.metrics.cost_calculator_core import APIProvider
from local_pulse.pipeline.metrics.cost_tracker import (
    CostTracker,
    get_global_cost_tracker,
    set_global_cost_tracker,
)


def test_snapshot_by_context_returns_detached_list() -> None:
    tracker = CostTracker()
    tracker.track_api_call(provider=APIProvider.OPENROUTER, cost=0.1)
    snapshot, _ = tracker.snapshot_by_context()

    snapshot.append(snapshot[0])
    second_snapshot, totals = tracker.snapshot_by_context()

    assert len(second_snapshot) == 1
    assert totals["total_calls"] == 1


def test_global_tracker_override() -> None:
    original = get_global_cost_tracker()
    replacement = CostTracker(max_history=5)
    try:
        set_global_cost_tracker(replacement)
        assert get_global_cost_tracker() is replacement
    finally:
        set_global_cost_tracker(original)
