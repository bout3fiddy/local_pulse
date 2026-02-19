"""Unit tests for MCP ingest apply handler."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import numpy as np
import pytest

from apps.mcp.protocol.errors import MCPError
from apps.mcp.security.tokens import MCPPrincipal
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import (
    IngestApplyDraftArgs,
    IngestGenerateEmbeddingArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
)

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from apps.mcp.services import tool_handlers  # noqa: E402

OWNER_EMAIL = "owner@example.com"
DRAFT_ID = "00000000-0000-0000-0000-000000000321"
RUN_ID = UUID("00000000-0000-0000-0000-000000000654")
EXPECTED_EMBEDDING_DIM = 2
INVALID_PARAMS_CODE = -32602


def _build_context() -> ToolContext:
    principal = MCPPrincipal(
        user_id="00000000-0000-0000-0000-000000000111",
        user_email=OWNER_EMAIL,
        token_id="00000000-0000-0000-0000-000000000222",
        scope="write",
    )
    return ToolContext(authorization="Bearer lp_mcp_test", principal=principal)


def _base_run_row() -> dict[str, object]:
    now = datetime.now(timezone.utc)
    return {
        "id": RUN_ID,
        "draft_id": UUID(DRAFT_ID),
        "owner_email": OWNER_EMAIL,
        "status": "queued",
        "poster_id": None,
        "event_url": None,
        "error_message": None,
        "blockers": [],
        "idempotency_key": None,
        "created_at": now,
        "updated_at": now,
    }


def _draft_row() -> dict[str, object]:
    now = datetime.now(timezone.utc)
    return {
        "id": UUID(DRAFT_ID),
        "user_email": OWNER_EMAIL,
        "image_storage_path": None,
        "urls": [],
        "ticket_url": None,
        "location_hint": "Utrecht, Netherlands",
        "extra_context": None,
        "status": "uploading",
        "error_message": None,
        "metadata": {},
        "created_at": now,
        "updated_at": now,
    }


def _research_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "sources": [
            {
                "url": "https://example.com/event",
                "source_type": "event",
                "confidence": 0.97,
                "evidence_snippets": ["Official event page with date/time/venue"],
            },
            {
                "url": "https://example.com/tickets",
                "source_type": "ticketing",
                "confidence": 0.91,
                "evidence_snippets": ["Ticketing page with matching title and schedule"],
            },
        ],
        "selection": {
            "event_page_url": "https://example.com/event",
            "ticketing_url": "https://example.com/tickets",
            "location_hint": "Utrecht, Netherlands",
            "venue_place_id": None,
            "extra_context": "Confirmed free-entry community art event.",
        },
        "ingestion_metadata": {
            "user_provided_urls": [
                "https://example.com/event",
                "https://example.com/tickets",
            ],
            "ticketing_url": "https://example.com/tickets",
            "location_hint": "Utrecht, Netherlands",
            "venue_place_id": None,
            "extra_context": "Caller-side evidence package.",
            "metadata": {"source": "unit-test"},
        },
    }


def _compiled_script() -> str:
    return """# Jazz Night at TivoliVredenburg

- **Date:** Wednesday, January 15, 2026
- **Time:** 20:00
- **Price:** EUR 15-25
- **Venue:** [TivoliVredenburg](@venue), Vredenburgkade 11, Utrecht
- **Ticketing:** https://example.com/tickets

Featuring [Amsterdam Jazz Quartet](@artist)
"""


def _agent_artifacts() -> dict[str, object]:
    return {
        "compiled_pulse_script": _compiled_script(),
        "embedding_vector": [0.1] * 960,
        "embedding_model": "text-embedding-3-large",
        "text_hash": "1234567890abcdef",
        "similarity_matches": [],
        "vision_media_provenance": [
            {
                "source_url": "https://example.com/poster.jpg",
                "source_domain": "example.com",
                "retrieval_method": "direct_image_url",
                "is_primary": True,
            }
        ],
        "vision_result": {
            "poster_text": "Jazz Night",
            "events": [
                {
                    "title": "Jazz Night at TivoliVredenburg",
                    "datetime": "2026-01-15T20:00:00+01:00",
                    "location": "Utrecht",
                }
            ],
        },
        "context_document_stage2": "context stage2",
        "context_document_final": "context final",
        "enriched_entities": [],
        "search_blob": {"title": "Jazz Night at TivoliVredenburg"},
    }


def _prompt_receipts() -> list[dict[str, str]]:
    hashes = tool_handlers._expected_prompt_hashes()  # noqa: SLF001 - internal contract fixture
    return [
        {
            "prompt_key": key,
            "prompt_hash": prompt_hash,
            "model": "gpt-5",
        }
        for key, prompt_hash in hashes.items()
    ]


@pytest.mark.asyncio
async def test_ingest_apply_returns_blocker_when_agent_artifacts_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()

    async def fake_update_ingest_run(**kwargs: object) -> dict[str, object]:
        updated = dict(run_row)
        status = kwargs.get("status")
        if isinstance(status, str):
            updated["status"] = status
        updated["error_message"] = kwargs.get("error_message")
        blockers = kwargs.get("blockers")
        updated["blockers"] = blockers if isinstance(blockers, list) else []
        return updated

    monkeypatch.setattr(tool_handlers, "_fetch_ingest_run_by_idempotency", AsyncMock(return_value=None))
    monkeypatch.setattr(tool_handlers, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row))
    monkeypatch.setattr(tool_handlers, "_create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(tool_handlers, "_update_ingest_run", AsyncMock(side_effect=fake_update_ingest_run))
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert result["blocking_reason"] == "missing_agent_artifacts"
    assert "missing_agent_artifacts" in result["blockers"]


@pytest.mark.asyncio
async def test_ingest_apply_requires_matching_prompt_receipts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()

    async def fake_update_ingest_run(**kwargs: object) -> dict[str, object]:
        updated = dict(run_row)
        status = kwargs.get("status")
        if isinstance(status, str):
            updated["status"] = status
        updated["error_message"] = kwargs.get("error_message")
        blockers = kwargs.get("blockers")
        updated["blockers"] = blockers if isinstance(blockers, list) else []
        return updated

    monkeypatch.setattr(tool_handlers, "_fetch_ingest_run_by_idempotency", AsyncMock(return_value=None))
    monkeypatch.setattr(tool_handlers, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row))
    monkeypatch.setattr(tool_handlers, "_create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(tool_handlers, "_update_ingest_run", AsyncMock(side_effect=fake_update_ingest_run))
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[
            {"prompt_key": "system", "prompt_hash": "ffffffff"},
            {"prompt_key": "vision_analysis", "prompt_hash": "ffffffff"},
            {"prompt_key": "compiler", "prompt_hash": "ffffffff"},
            {"prompt_key": "verifier", "prompt_hash": "ffffffff"},
        ],
    )
    result = await tool_handlers.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert "directives_profile_mismatch" in result["blockers"]


@pytest.mark.asyncio
async def test_ingest_apply_returns_blocker_when_embedding_dim_invalid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()

    async def fake_update_ingest_run(**kwargs: object) -> dict[str, object]:
        updated = dict(run_row)
        status = kwargs.get("status")
        if isinstance(status, str):
            updated["status"] = status
        updated["error_message"] = kwargs.get("error_message")
        blockers = kwargs.get("blockers")
        updated["blockers"] = blockers if isinstance(blockers, list) else []
        return updated

    artifacts = _agent_artifacts()
    artifacts["embedding_vector"] = [0.1, 0.2]

    monkeypatch.setattr(tool_handlers, "_fetch_ingest_run_by_idempotency", AsyncMock(return_value=None))
    monkeypatch.setattr(tool_handlers, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row))
    monkeypatch.setattr(tool_handlers, "_create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(tool_handlers, "_update_ingest_run", AsyncMock(side_effect=fake_update_ingest_run))
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
        agent_artifacts=artifacts,
    )
    result = await tool_handlers.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert "invalid_embedding_vector_dim" in result["blockers"]


@pytest.mark.asyncio
async def test_ingest_apply_rejects_webpage_screenshot_vision_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()

    async def fake_update_ingest_run(**kwargs: object) -> dict[str, object]:
        updated = dict(run_row)
        status = kwargs.get("status")
        if isinstance(status, str):
            updated["status"] = status
        updated["error_message"] = kwargs.get("error_message")
        blockers = kwargs.get("blockers")
        updated["blockers"] = blockers if isinstance(blockers, list) else []
        return updated

    artifacts = _agent_artifacts()
    artifacts["vision_media_provenance"] = [
        {
            "source_url": "https://example.com/event-page.png",
            "retrieval_method": "webpage_screenshot",
            "is_primary": True,
        }
    ]

    monkeypatch.setattr(tool_handlers, "_fetch_ingest_run_by_idempotency", AsyncMock(return_value=None))
    monkeypatch.setattr(tool_handlers, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row))
    monkeypatch.setattr(tool_handlers, "_create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(tool_handlers, "_update_ingest_run", AsyncMock(side_effect=fake_update_ingest_run))
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
        agent_artifacts=artifacts,
    )
    result = await tool_handlers.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert "screenshot_media_disallowed" in result["blockers"]


@pytest.mark.asyncio
async def test_ingest_apply_uses_apply_only_bundle_and_propagates_research_urls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    captured_kwargs: dict[str, object] = {}

    async def fake_update_ingest_run(**kwargs: object) -> dict[str, object]:
        updated = dict(run_row)
        status = kwargs.get("status")
        if isinstance(status, str):
            updated["status"] = status
        poster_id = kwargs.get("poster_id")
        if isinstance(poster_id, str):
            updated["poster_id"] = UUID(poster_id)
        event_url = kwargs.get("event_url")
        if isinstance(event_url, str):
            updated["event_url"] = event_url
        updated["error_message"] = kwargs.get("error_message")
        blockers = kwargs.get("blockers")
        updated["blockers"] = blockers if isinstance(blockers, list) else []
        return updated

    async def fake_apply_prepared_bundle(**kwargs: object) -> SimpleNamespace:
        captured_kwargs.update(kwargs)
        return SimpleNamespace(
            status="applied",
            poster_id="11111111-1111-1111-1111-111111111111",
            event_url="https://localpulse.test/event/11111111-1111-1111-1111-111111111111/",
            errors=None,
            existing_poster_id=None,
        )

    monkeypatch.setattr(tool_handlers, "_fetch_ingest_run_by_idempotency", AsyncMock(return_value=None))
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_for_owner",
        AsyncMock(side_effect=[draft_row, draft_row]),
    )
    monkeypatch.setattr(tool_handlers, "_create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(tool_handlers, "_update_ingest_run", AsyncMock(side_effect=fake_update_ingest_run))
    monkeypatch.setattr(tool_handlers, "_save_draft_processing_state", AsyncMock(return_value=None))
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        tool_handlers,
        "_compute_draft_publishability",
        AsyncMock(return_value={"publish_ready": True}),
    )
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())
    monkeypatch.setattr(
        "apps.agent.pipeline.prepared_bundle.apply_prepared_bundle",
        fake_apply_prepared_bundle,
    )

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
        agent_artifacts=_agent_artifacts(),
    )
    result = await tool_handlers.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "compiled"
    assert result["publish_ready"] is True

    prepared_bundle = captured_kwargs["prepared_bundle"]
    assert isinstance(prepared_bundle, dict)
    apply_payload = prepared_bundle["apply_payload"]
    assert apply_payload["compiled_pulse_script"].strip() == _compiled_script().strip()
    assert apply_payload["media_items"][0]["storage_path"].startswith("supabase://")

    metadata = apply_payload["ingestion_metadata"]
    urls = metadata["user_provided_urls"]
    assert "https://example.com/event" in urls
    assert "https://example.com/tickets" in urls


@pytest.mark.asyncio
async def test_ingest_apply_idempotency_reuses_failed_run_without_insert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    run_row["status"] = "failed"
    run_row["blockers"] = ["apply_failed"]
    draft_row = _draft_row()
    create_run_mock = AsyncMock(return_value=_base_run_row())

    monkeypatch.setattr(tool_handlers, "_fetch_ingest_run_by_idempotency", AsyncMock(return_value=run_row))
    monkeypatch.setattr(tool_handlers, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row))
    monkeypatch.setattr(tool_handlers, "_create_ingest_run", create_run_mock)
    monkeypatch.setattr(
        tool_handlers,
        "_compute_draft_publishability",
        AsyncMock(return_value={"publish_ready": False}),
    )
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        idempotency_key="dedupe-key-1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers.ingest_apply_draft_handler(args, _build_context())

    assert result["idempotency_hit"] is True
    assert result["status"] == "failed"
    create_run_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_ingest_generate_embedding_returns_artifact_patch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()

    async def fake_fetch_embedding(_self, _image_path=None, *, image_bytes=None):
        assert image_bytes == b"poster-bytes"
        return SimpleNamespace(
            embedding=np.array([0.25, 0.75], dtype=np.float32),
            similar_posters=[{"poster_id": "p1", "similarity": 0.91}],
            processing_time=0.42,
        )

    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        tool_handlers,
        "_download_draft_media_bytes",
        AsyncMock(return_value=b"poster-bytes"),
    )
    monkeypatch.setattr(
        "apps.ingestion.core.embedding_service.EmbeddingService.fetch_embedding",
        fake_fetch_embedding,
    )
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    result = await tool_handlers.ingest_generate_embedding_handler(
        IngestGenerateEmbeddingArgs(
            draft_id=DRAFT_ID,
            min_similarity=None,
            top_n=None,
        ),
        _build_context(),
    )

    assert result["draft_id"] == DRAFT_ID
    assert result["embedding_dim"] == EXPECTED_EMBEDDING_DIM
    assert result["embedding_vector"] == [0.25, 0.75]
    assert result["similarity_matches"] == [{"poster_id": "p1", "similarity": 0.91}]
    assert result["agent_artifacts_patch"]["embedding_vector"] == [0.25, 0.75]
    assert result["agent_artifacts_patch"]["text_hash"]


@pytest.mark.asyncio
async def test_ingest_generate_embedding_requires_image_media(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_media_rows",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(tool_handlers.frontend_db, "pool", object())

    with pytest.raises(MCPError) as exc_info:
        await tool_handlers.ingest_generate_embedding_handler(
            IngestGenerateEmbeddingArgs(
                draft_id=DRAFT_ID,
                min_similarity=None,
                top_n=None,
            ),
            _build_context(),
        )

    assert exc_info.value.code == INVALID_PARAMS_CODE


@pytest.mark.asyncio
async def test_ingest_validate_vision_result_flags_screenshot_media(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )

    result = await tool_handlers.ingest_validate_vision_result_handler(
        IngestValidateVisionResultArgs(
            draft_id=DRAFT_ID,
            directives_version="2026-02-19.1",
            vision_result={"events": [{"title": "Eggshibition"}]},
            media_provenance=[
                {
                    "source_url": "https://example.com/page.png",
                    "retrieval_method": "webpage_screenshot",
                    "is_primary": True,
                }
            ],
            strict_mode=True,
        ),
        _build_context(),
    )

    assert result["ok"] is False
    assert "screenshot_media_disallowed" in result["blockers"]


@pytest.mark.asyncio
async def test_ingest_get_directives_returns_apply_template_and_prompt_receipts() -> None:
    result = await tool_handlers.ingest_get_directives_handler(
        tool_handlers.IngestGetDirectivesArgs(),
        _build_context(),
    )

    assert result["directives_version"] == "2026-02-19.1"
    assert "apply_request_template" in result
    assert result["apply_request_template"]["research_payload"]["schema_version"] == "1.0"
    assert "prompt_receipts_expected" in result
    keys = [item["prompt_key"] for item in result["prompt_receipts_expected"]]
    assert keys == ["system", "vision_analysis", "compiler", "verifier"]


@pytest.mark.asyncio
async def test_ingest_validate_apply_request_accepts_golden_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()

    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(
        tool_handlers,
        "_fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )

    args = IngestValidateApplyRequestArgs(
        draft_id=DRAFT_ID,
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
        agent_artifacts=_agent_artifacts(),
    )
    result = await tool_handlers.ingest_validate_apply_request_handler(args, _build_context())

    assert result["ok"] is True
    assert result["can_apply"] is True
    assert result["blockers"] == []
    assert result["media_items_count"] == 1
