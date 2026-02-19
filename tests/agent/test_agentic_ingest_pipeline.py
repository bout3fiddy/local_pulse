from __future__ import annotations

from typing import Any, cast

import pytest
from asyncpg import Pool

from apps.agent.api import routes
from apps.agent.api.run_registry import RunRegistry
from apps.agent.pipeline.pi_orchestrator import PiAgentResult
from apps.agent.pipeline.prepared_bundle import (
    PREPARED_BUNDLE_SCHEMA_VERSION,
    ApplyResult,
    PrepareResult,
)
from apps.agent.util.run_artifacts import append_event, ensure_run_dir_async, read_events
from apps.shared import url_validator


@pytest.mark.asyncio
async def test_run_ingest_uses_prepare_and_apply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])
    registry = RunRegistry()
    record = await registry.create_run(
        mode="agentic", draft_id=None, owner_email="test@example.com"
    )
    called: dict[str, Any] = {}

    async def fake_run_pi_agent(**kwargs: Any) -> PiAgentResult:
        called["pi"] = kwargs
        return PiAgentResult(
            payload={
                "user_provided_urls": ["https://example.com/event"],
                "ticketing_url": "https://tickets.example.com/event",
                "location_hint": "Test City",
            },
            session_id=None,
        )

    prepared_bundle = {
        "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
        "run_id": record.run_id,
        "apply_payload": {
            "compiled_pulse_script": "# Test Event\n",
            "region": None,
        },
    }
    prepared_summary = {
        "title": "Test Event",
        "date": "2026-01-01",
        "venue_name": "Test Venue",
        "required_fields_missing": [],
    }

    async def fake_prepare_bundle(**kwargs: Any) -> PrepareResult:
        called["prepare"] = kwargs
        return PrepareResult(
            status="compiled",
            prepared_bundle=prepared_bundle,
            prepared_bundle_summary=prepared_summary,
            staged_media_path=None,
            duplicate_of=None,
            warnings=[],
            error_message=None,
        )

    async def fake_apply_prepared_bundle(**kwargs: Any) -> ApplyResult:
        called["apply"] = kwargs
        return ApplyResult(
            status="applied",
            poster_id="poster-123",
            event_url="https://example.com/event/poster-123",
        )

    async def fake_update_draft(**kwargs: Any) -> None:
        called["draft"] = kwargs

    monkeypatch.setattr(routes, "run_pi_agent", fake_run_pi_agent)
    monkeypatch.setattr(routes, "prepare_bundle", fake_prepare_bundle)
    monkeypatch.setattr(routes, "apply_prepared_bundle", fake_apply_prepared_bundle)
    monkeypatch.setattr(routes, "_update_draft", fake_update_draft)

    await routes._run_ingest(
        registry=registry,
        run_id=record.run_id,
        file_bytes=b"test-bytes",
        filename="poster.jpg",
        content_type="image/jpeg",
        media_type="image",
        mode="agentic",
        user_provided_urls=None,
        metadata=None,
        overrides=None,
        location_hint=None,
        venue_place_id=None,
        extra_context=None,
        ticketing_url=None,
        draft_id=None,
        draft_metadata=None,
        authorization=None,
        db_pool=cast(Pool, object()),
        user_email="test@example.com",
    )

    assert "apply" in called
    assert called["pi"]["output_tool"] == "assemble_ingestion_metadata"
    assert called["prepare"]["user_provided_urls"] == ["https://example.com/event"]
    assert called["prepare"]["scraper_mode"] == "structured"
    assert called["prepare"]["allow_server_scraping"] is False
    assert called["apply"]["publish"] is False
    assert called["apply"]["prepared_bundle"] == prepared_bundle

    updated = await registry.get(record.run_id)
    assert updated is not None
    assert updated.status == "compiled"
    assert updated.poster_id == "poster-123"


@pytest.mark.asyncio
async def test_run_ingest_emits_agentic_prepare_started_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])
    registry = RunRegistry()
    record = await registry.create_run(
        mode="agentic", draft_id=None, owner_email="test@example.com"
    )

    async def fake_run_pi_agent(**_kwargs: Any) -> PiAgentResult:
        run_dir = await ensure_run_dir_async(record.run_id)
        await append_event(run_dir, {"type": "agentic_inputs_started"})
        return PiAgentResult(
            payload={"user_provided_urls": ["https://example.com/event"]},
            session_id=None,
        )

    prepared_bundle = {
        "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
        "run_id": record.run_id,
        "apply_payload": {
            "compiled_pulse_script": "# Test Event\n",
            "region": None,
        },
    }

    async def fake_prepare_bundle(**_kwargs: Any) -> PrepareResult:
        return PrepareResult(
            status="compiled",
            prepared_bundle=prepared_bundle,
            prepared_bundle_summary={
                "title": "Test Event",
                "date": "2026-01-01",
                "venue_name": "Test Venue",
                "required_fields_missing": [],
            },
            staged_media_path=None,
            duplicate_of=None,
            warnings=[],
            error_message=None,
        )

    async def fake_apply_prepared_bundle(**_kwargs: Any) -> ApplyResult:
        return ApplyResult(
            status="applied",
            poster_id="poster-123",
            event_url="https://example.com/event/poster-123",
        )

    async def fake_update_draft(**_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(routes, "run_pi_agent", fake_run_pi_agent)
    monkeypatch.setattr(routes, "prepare_bundle", fake_prepare_bundle)
    monkeypatch.setattr(routes, "apply_prepared_bundle", fake_apply_prepared_bundle)
    monkeypatch.setattr(routes, "_update_draft", fake_update_draft)

    await routes._run_ingest(
        registry=registry,
        run_id=record.run_id,
        file_bytes=b"test-bytes",
        filename="poster.jpg",
        content_type="image/jpeg",
        media_type="image",
        mode="agentic",
        user_provided_urls=None,
        metadata=None,
        overrides=None,
        location_hint=None,
        venue_place_id=None,
        extra_context=None,
        ticketing_url=None,
        draft_id=None,
        draft_metadata=None,
        authorization=None,
        db_pool=cast(Pool, object()),
        user_email="test@example.com",
    )

    run_dir = await ensure_run_dir_async(record.run_id)
    events = await read_events(run_dir)
    started_events = [
        event for event in events if event.get("type") == "agentic_inputs_started"
    ]
    assert len(started_events) == 1
