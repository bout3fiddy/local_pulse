"""Search usage and cost estimation helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from apps.agentic_gateway.settings import AgenticGatewaySettings
from apps.agentic_gateway.util.run_artifacts import append_event, ensure_run_dir_async

SearchOperation = Literal["search", "contents"]


@dataclass(frozen=True)
class UsageEstimate:
    operation: SearchOperation
    units: int
    estimated_cost_units: float


def estimate_search_units(*, num_results: int) -> int:
    # Exa search is billed per request; keep a simple unit-based estimate.
    _ = num_results
    return 1


def estimate_contents_units(*, url_count: int, subpages: int | None) -> int:
    if url_count <= 0:
        return 0
    multiplier = max(1, (subpages or 0))
    return url_count * multiplier


def estimate_cost_units(
    *,
    operation: SearchOperation,
    units: int,
    settings: AgenticGatewaySettings,
) -> float:
    if operation == "search":
        return units * settings.exa_cost_per_search_unit
    return units * settings.exa_cost_per_contents_unit


async def record_search_metrics(
    *,
    run_id: str | None,
    operation: SearchOperation,
    units: int,
    settings: AgenticGatewaySettings,
    stage: str | None,
    payload: dict[str, object],
) -> None:
    if not run_id:
        return
    run_dir = await ensure_run_dir_async(run_id)
    estimate = UsageEstimate(
        operation=operation,
        units=units,
        estimated_cost_units=estimate_cost_units(
            operation=operation,
            units=units,
            settings=settings,
        ),
    )
    await append_event(
        run_dir,
        {
            "type": "search_metrics",
            "payload": {
                "provider": "exa",
                "operation": estimate.operation,
                "units": estimate.units,
                "estimated_cost_units": estimate.estimated_cost_units,
                "stage": stage,
                "payload": payload,
            },
        },
    )


__all__ = [
    "SearchOperation",
    "UsageEstimate",
    "estimate_contents_units",
    "estimate_search_units",
    "record_search_metrics",
]
