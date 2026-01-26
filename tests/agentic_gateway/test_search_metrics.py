from __future__ import annotations

import json

import pytest

from apps.agentic_gateway.search.metrics import (
    estimate_contents_units,
    estimate_search_units,
    record_search_metrics,
)
from apps.agentic_gateway.settings import AgenticGatewaySettings
from apps.agentic_gateway.util.run_artifacts import run_root


@pytest.mark.asyncio
async def test_record_search_metrics_writes_event() -> None:
    settings = AgenticGatewaySettings(exa_cost_per_search_unit=2.0, exa_cost_per_contents_unit=0.5)

    run_id = "test-run-metrics"
    await record_search_metrics(
        run_id=run_id,
        operation="search",
        units=estimate_search_units(num_results=8),
        settings=settings,
        stage="search",
        payload={"query_preview": "Dance Night"},
    )

    events_path = run_root() / run_id / "events.jsonl"
    assert events_path.exists()
    data = events_path.read_text(encoding="utf-8").strip().splitlines()
    event = json.loads(data[-1])
    assert event["type"] == "search_metrics"
    assert event["payload"]["estimated_cost_units"] == 2.0

    # cleanup
    run_dir = run_root() / run_id
    if run_dir.exists():
        for file in run_dir.iterdir():
            file.unlink()
        run_dir.rmdir()
    if run_root().exists() and not any(run_root().iterdir()):
        run_root().rmdir()


def test_estimate_contents_units() -> None:
    assert estimate_contents_units(url_count=2, subpages=3) == 6
    assert estimate_contents_units(url_count=1, subpages=None) == 1
