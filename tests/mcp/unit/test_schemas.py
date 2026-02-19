"""Unit tests for MCP tool schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from apps.mcp.tools.schemas import (
    DraftCreateArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
    IngestApplyDraftArgs,
    IngestGenerateEmbeddingArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
)


def _research_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "sources": [
            {
                "url": "https://example.com/event",
                "source_type": "event",
                "confidence": 0.95,
                "evidence_snippets": ["Event title and schedule"],
            }
        ],
        "selection": {
            "event_page_url": "https://example.com/event",
            "ticketing_url": None,
            "location_hint": "Utrecht, Netherlands",
            "venue_place_id": None,
            "extra_context": "Independent event page with confirmed date/time.",
        },
        "ingestion_metadata": {
            "user_provided_urls": ["https://example.com/event"],
            "ticketing_url": None,
            "location_hint": "Utrecht, Netherlands",
            "venue_place_id": None,
            "extra_context": "Caller-side research metadata",
            "metadata": {"source": "unit-test"},
        },
    }


@pytest.mark.parametrize("args_model", [DraftCreateArgs, DraftUpdateArgs, DraftSaveArgs])
def test_client_cannot_set_ready_status(args_model: type[object]) -> None:
    with pytest.raises(ValidationError):
        if args_model is DraftCreateArgs:
            DraftCreateArgs(status="ready")
            return
        if args_model is DraftUpdateArgs:
            DraftUpdateArgs(
                draft_id="00000000-0000-0000-0000-000000000123",
                status="ready",
            )
            return
        DraftSaveArgs(
            draft_id="00000000-0000-0000-0000-000000000123",
            status="ready",
        )


def test_ingest_apply_draft_accepts_object_payload() -> None:
    args = IngestApplyDraftArgs(
        draft_id="00000000-0000-0000-0000-000000000123",
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[
            {"prompt_key": "system", "prompt_hash": "abc12345"},
            {"prompt_key": "vision_analysis", "prompt_hash": "def67890"},
            {"prompt_key": "compiler", "prompt_hash": "deadbeef"},
            {"prompt_key": "verifier", "prompt_hash": "feedcafe"},
        ],
        force_create=False,
    )
    assert args.research_payload.schema_version == "1.0"
    assert args.directives_version == "2026-02-19.1"


def test_ingest_apply_draft_rejects_string_payload() -> None:
    with pytest.raises(ValidationError):
        IngestApplyDraftArgs(
            draft_id="00000000-0000-0000-0000-000000000123",
            research_payload='{"schema_version":"1.0"}',  # type: ignore[arg-type]
        )


def test_ingest_validate_apply_request_shares_apply_shape() -> None:
    args = IngestValidateApplyRequestArgs(
        draft_id="00000000-0000-0000-0000-000000000123",
        research_payload=_research_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[
            {"prompt_key": "system", "prompt_hash": "abc12345"},
            {"prompt_key": "vision_analysis", "prompt_hash": "def67890"},
            {"prompt_key": "compiler", "prompt_hash": "deadbeef"},
            {"prompt_key": "verifier", "prompt_hash": "feedcafe"},
        ],
        agent_artifacts={
            "compiled_pulse_script": "# Event\n\n## Event Details\n- Date: ...\n",
            "embedding_vector": [0.0],
            "vision_result": {"events": [{"title": "Event"}]},
            "vision_media_provenance": [
                {
                    "source_url": "https://example.com/poster.jpg",
                    "retrieval_method": "direct_image_url",
                }
            ],
        },
    )
    assert args.draft_id == "00000000-0000-0000-0000-000000000123"


def test_ingest_generate_embedding_args_validate_bounds() -> None:
    min_similarity = 0.9
    top_n = 10
    args = IngestGenerateEmbeddingArgs(
        draft_id="00000000-0000-0000-0000-000000000123",
        min_similarity=min_similarity,
        top_n=top_n,
    )
    assert args.min_similarity == min_similarity
    assert args.top_n == top_n

    with pytest.raises(ValidationError):
        IngestGenerateEmbeddingArgs(
            draft_id="00000000-0000-0000-0000-000000000123",
            min_similarity=1.1,
        )

    with pytest.raises(ValidationError):
        IngestGenerateEmbeddingArgs(
            draft_id="00000000-0000-0000-0000-000000000123",
            top_n=0,
        )


def test_validate_vision_result_args_requires_provenance() -> None:
    args = IngestValidateVisionResultArgs(
        draft_id="00000000-0000-0000-0000-000000000123",
        directives_version="2026-02-19.1",
        vision_result={"events": [{"title": "Eggshibition"}]},
        media_provenance=[
            {
                "source_url": "https://example.com/poster.jpg",
                "retrieval_method": "direct_image_url",
                "is_primary": True,
            }
        ],
        strict_mode=True,
    )
    assert args.media_provenance[0].source_domain == "example.com"

    with pytest.raises(ValidationError):
        IngestValidateVisionResultArgs(
            draft_id="00000000-0000-0000-0000-000000000123",
            directives_version="2026-02-19.1",
            vision_result={"events": []},
            media_provenance=[{"retrieval_method": "direct_image_url"}],
        )
