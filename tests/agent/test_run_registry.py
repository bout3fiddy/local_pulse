from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from apps.agent.api.run_registry import RunRegistry
from apps.agent.settings import get_agentic_settings
from apps.agent.util.run_artifacts import run_root


@pytest.mark.asyncio
async def test_run_registry_create_and_update() -> None:
    registry = RunRegistry()
    record = await registry.create_run(
        mode="manual",
        draft_id="draft-1",
        owner_email="user@example.com",
    )
    assert record.run_id
    assert record.status == "queued"
    assert record.draft_id == "draft-1"

    updated = await registry.update(record.run_id, status="processing", poster_id="poster-1")
    assert updated
    assert updated.status == "processing"
    assert updated.poster_id == "poster-1"

    completed = await registry.update(record.run_id, status="compiled")
    assert completed
    assert completed.status == "compiled"

    run_dir = Path(record.run_dir or "")
    assert run_dir.exists()
    assert (run_dir / "run.json").exists()
    events_path = run_dir / "events.jsonl"
    assert events_path.exists()
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    assert any(event.get("type") == "run_completed" for event in events)
    metrics_path = run_dir / "run_metrics.json"
    assert metrics_path.exists()
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert metrics["status"] == "compiled"

    # cleanup
    shutil.rmtree(run_dir, ignore_errors=True)
    root = run_root()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()


@pytest.mark.asyncio
async def test_run_registry_idempotency_reuse() -> None:
    registry = RunRegistry()
    record, created = await registry.create_or_get_run(
        mode="agentic",
        draft_id="draft-1",
        owner_email="user@example.com",
        idempotency_key="key-1",
    )
    assert created is True
    record_again, created_again = await registry.create_or_get_run(
        mode="agentic",
        draft_id="draft-2",
        owner_email="user@example.com",
        idempotency_key="key-1",
    )
    assert created_again is False
    assert record_again.run_id == record.run_id
    assert record_again.draft_id == "draft-1"

    await registry.update(record.run_id, status="failed")
    record_retry, created_retry = await registry.create_or_get_run(
        mode="agentic",
        draft_id="draft-3",
        owner_email="user@example.com",
        idempotency_key="key-1",
    )
    assert created_retry is True
    assert record_retry.run_id != record.run_id

    for run_dir in (record.run_dir, record_retry.run_dir):
        if run_dir:
            shutil.rmtree(run_dir, ignore_errors=True)
    root = run_root()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()


@pytest.mark.asyncio
async def test_run_registry_purges_terminal_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUN_REGISTRY_RETENTION_SECONDS", "1")
    get_agentic_settings.cache_clear()
    registry = RunRegistry()

    record = await registry.create_run(
        mode="agentic",
        draft_id="draft-1",
        owner_email="user@example.com",
        idempotency_key="key-1",
    )
    await registry.update(record.run_id, status="compiled")

    record.updated_at = "2000-01-01T00:00:00"

    trigger_record = await registry.create_run(
        mode="agentic",
        draft_id="draft-2",
        owner_email="user@example.com",
    )

    assert record.run_id not in registry._runs

    record_retry, created_retry = await registry.create_or_get_run(
        mode="agentic",
        draft_id="draft-3",
        owner_email="user@example.com",
        idempotency_key="key-1",
    )
    assert created_retry is True
    assert record_retry.run_id != record.run_id

    for run_dir in (record.run_dir, record_retry.run_dir, trigger_record.run_dir):
        if run_dir:
            shutil.rmtree(run_dir, ignore_errors=True)
    root = run_root()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()
    get_agentic_settings.cache_clear()
