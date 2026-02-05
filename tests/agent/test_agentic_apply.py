from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from asyncpg import Pool

from apps.agent.api import routes
from apps.agent.api.models import ApplyRequest
from apps.agent.api.rate_limiter import RateLimiter
from apps.agent.api.run_registry import RunRegistry
from apps.agent.pipeline.prepared_bundle import ApplyResult, PREPARED_BUNDLE_SCHEMA_VERSION


@pytest.mark.asyncio
async def test_apply_uses_prepared_bundle_artifact(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    registry = RunRegistry()
    record = await registry.create_run(
        mode="agentic",
        draft_id=None,
        owner_email="user@example.com",
    )
    run_dir = tmp_path / record.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    prepared_bundle = {
        "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
        "run_id": record.run_id,
        "apply_payload": {"compiled_pulse_script": "# Event\n", "region": None},
    }
    (run_dir / "prepared_bundle.json").write_text(
        json.dumps(prepared_bundle),
        encoding="utf-8",
    )

    async def fake_ensure_run_dir_async(run_id: str) -> Path:
        assert run_id == record.run_id
        return run_dir

    async def fake_apply_prepared_bundle(**kwargs: Any) -> ApplyResult:
        assert kwargs["prepared_bundle"] == prepared_bundle
        return ApplyResult(
            status="applied",
            poster_id="poster-123",
            event_url="https://example.com/event/poster-123",
        )

    async def fake_enforce_rate_limit(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(routes, "ensure_run_dir_async", fake_ensure_run_dir_async)
    monkeypatch.setattr(routes, "apply_prepared_bundle", fake_apply_prepared_bundle)
    monkeypatch.setattr(routes, "_enforce_rate_limit", fake_enforce_rate_limit)

    payload = ApplyRequest(
        run_id=record.run_id,
        prepared_bundle={"run_id": "evil"},
    )
    response = await routes.apply(
        payload,
        registry=registry,
        limiter=RateLimiter(limit=10, window_seconds=60),
        db_pool=cast(Pool, object()),
        _user_email="user@example.com",
    )

    assert response.status == "applied"
