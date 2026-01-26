from __future__ import annotations

import argparse
import json
from pathlib import Path

from apps.agentic_gateway.cli import _cmd_aggregate_run_metrics
from apps.agentic_gateway.util.run_artifacts import run_root


def test_aggregate_run_metrics_writes_summary(tmp_path: Path) -> None:
    run_dir = run_root()
    run_dir.mkdir(parents=True, exist_ok=True)

    first = run_dir / "run-1"
    second = run_dir / "run-2"
    first.mkdir(exist_ok=True)
    second.mkdir(exist_ok=True)

    first_metrics = {
        "run_id": "run-1",
        "status": "compiled",
        "created_at": "2026-01-01T12:00:00",
        "updated_at": "2026-01-01T12:05:00",
        "duration_seconds": 300.0,
        "metrics": {
            "search_units": 2,
            "contents_units": 3,
            "estimated_cost_units": 1.5,
        },
    }
    second_metrics = {
        "run_id": "run-2",
        "status": "failed",
        "created_at": "2026-01-01T13:00:00",
        "updated_at": "2026-01-01T13:01:00",
        "duration_seconds": 60.0,
        "metrics": {
            "search_units": 1,
            "contents_units": 0,
            "estimated_cost_units": 0.5,
        },
    }

    (first / "run_metrics.json").write_text(json.dumps(first_metrics), encoding="utf-8")
    (second / "run_metrics.json").write_text(json.dumps(second_metrics), encoding="utf-8")

    out_dir = tmp_path / "metrics"
    args = argparse.Namespace(date="2026-01-01", out_dir=str(out_dir))
    _cmd_aggregate_run_metrics(args)

    output_path = out_dir / "2026-01-01.json"
    summary = json.loads(output_path.read_text(encoding="utf-8"))
    assert summary["total_runs"] == 2
    assert summary["compiled_runs"] == 1
    assert summary["failed_runs"] == 1
    assert summary["total_search_units"] == 3
    assert summary["total_contents_units"] == 3

    for file in first.iterdir():
        file.unlink()
    for file in second.iterdir():
        file.unlink()
    first.rmdir()
    second.rmdir()
    if run_dir.exists() and not any(run_dir.iterdir()):
        run_dir.rmdir()
