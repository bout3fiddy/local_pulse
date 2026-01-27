"""Run artifact utilities for the agentic gateway."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import aiofiles

from apps.agentic_gateway.util.jsonio import json_dumps
from apps.shared.path_utils import validate_path_component


def repo_root() -> Path:
    """Resolve the repository root based on this file location."""

    return Path(__file__).resolve().parents[3]


def run_root() -> Path:
    """Return the root directory for agentic run artifacts."""

    return repo_root() / ".agentic_runs"


def ensure_run_dir(run_id: str) -> Path:
    """Create (if needed) and return the run directory for a run_id."""

    if not validate_path_component(run_id):
        raise ValueError("Invalid run_id path component")

    root = run_root()
    root.mkdir(parents=True, exist_ok=True)
    run_dir = root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


async def ensure_run_dir_async(run_id: str) -> Path:
    """Async wrapper for ensure_run_dir to avoid blocking the event loop."""

    return await asyncio.to_thread(ensure_run_dir, run_id)


async def write_json(path: Path, payload: Any) -> None:
    """Write JSON data to disk (async)."""

    async with aiofiles.open(path, "w", encoding="utf-8") as handle:
        await handle.write(json_dumps(payload))


async def write_artifact(
    run_dir: Path,
    filename: str,
    payload: Any,
    *,
    artifact_kind: str | None = None,
    event_type: str = "artifact_written",
) -> Path:
    """Write an artifact and record it in the run event stream."""

    if not validate_path_component(filename):
        raise ValueError("Invalid artifact filename")

    path = run_dir / filename
    await write_json(path, payload)
    await append_event(
        run_dir,
        {
            "type": event_type,
            "payload": {"name": filename, "kind": artifact_kind},
        },
    )
    return path


async def append_event(run_dir: Path, event: dict[str, Any]) -> None:
    """Append a JSONL event to the run events log (async)."""

    log_path = run_dir / "events.jsonl"
    event_with_ts = {"timestamp": datetime.utcnow().isoformat(), **event}
    line = json_dumps(event_with_ts, indent=None) + "\n"
    async with aiofiles.open(log_path, "a", encoding="utf-8") as handle:
        await handle.write(line)


async def read_events(run_dir: Path) -> list[dict[str, Any]]:
    """Read JSONL events for a run (async)."""

    log_path = run_dir / "events.jsonl"
    if not log_path.exists():
        return []
    events: list[dict[str, Any]] = []
    async with aiofiles.open(log_path, encoding="utf-8") as handle:
        async for line in handle:
            raw = line.strip()
            if not raw:
                continue
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    return events


async def summarize_search_metrics(run_dir: Path) -> dict[str, Any]:
    """Aggregate Exa search metrics from run events."""

    events = await read_events(run_dir)
    total_cost = 0.0
    totals = {"search": 0, "contents": 0}
    for event in events:
        if event.get("type") != "search_metrics":
            continue
        payload = event.get("payload") or {}
        op = payload.get("operation")
        units = payload.get("units", 0)
        if op in totals:
            totals[op] += int(units or 0)
        total_cost += float(payload.get("estimated_cost_units") or 0.0)

    return {
        "search_units": totals["search"],
        "contents_units": totals["contents"],
        "estimated_cost_units": total_cost,
    }


__all__ = [
    "append_event",
    "ensure_run_dir",
    "ensure_run_dir_async",
    "read_events",
    "repo_root",
    "run_root",
    "summarize_search_metrics",
    "write_artifact",
    "write_json",
]
