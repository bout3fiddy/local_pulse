"""Unit tests for MCP tool schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from local_pulse.mcp.tools.schemas import (
    DraftCreateArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
    IngestApplyDraftArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
    ResearchIngestionMetadataArgs,
    ResearchSelectionArgs,
    ResearchSourceArgs,
    SearchEventsArgs,
    VisionMediaProvenanceArgs,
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


def _stage0_payload() -> dict[str, object]:
    return {
        "research_payload": _research_payload(),
        "vision_result": {
            "poster_text": "Eggshibition",
            "events": [{"title": "Eggshibition"}],
        },
        "vision_media_provenance": [
            {
                "source_url": "https://example.com/poster.jpg",
                "retrieval_method": "direct_image_url",
                "is_primary": True,
            }
        ],
        "vision_model": "gpt-4.1-mini",
        "vision_processing_time": 0.25,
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
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[
            {"prompt_key": "system", "prompt_hash": "abc12345"},
        ],
        force_create=False,
    )
    assert args.stage0_payload.research_payload.schema_version == "1.0"
    assert args.directives_version == "2026-02-19.1"


def test_ingest_apply_draft_rejects_string_payload() -> None:
    with pytest.raises(ValidationError):
        IngestApplyDraftArgs(
            draft_id="00000000-0000-0000-0000-000000000123",
            stage0_payload='{"schema_version":"1.0"}',  # type: ignore[arg-type]
        )


def test_ingest_validate_apply_request_shares_apply_shape() -> None:
    args = IngestValidateApplyRequestArgs(
        draft_id="00000000-0000-0000-0000-000000000123",
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[
            {"prompt_key": "system", "prompt_hash": "abc12345"},
        ],
    )
    assert args.draft_id == "00000000-0000-0000-0000-000000000123"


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


def test_search_events_timezone_requires_time_intent() -> None:
    with pytest.raises(ValidationError, match="timezone requires time_intent"):
        SearchEventsArgs(query="test", timezone="Europe/Amsterdam")


def test_search_events_rejects_invalid_timezone() -> None:
    with pytest.raises(ValidationError, match="Invalid timezone"):
        SearchEventsArgs(query="test", time_intent="today", timezone="Mars/Phobos")


def test_search_events_accepts_valid_timezone() -> None:
    args = SearchEventsArgs(query="test", time_intent="today", timezone="Europe/Amsterdam")
    assert args.timezone == "Europe/Amsterdam"


@pytest.mark.parametrize(
    "args_model,payload",
    [
        (
            VisionMediaProvenanceArgs,
            {
                "source_url": "notaurl",
                "retrieval_method": "direct_image_url",
            },
        ),
        (
            ResearchSourceArgs,
            {
                "url": "notaurl",
                "source_type": "event",
                "confidence": 0.9,
                "evidence_snippets": ["snippet"],
            },
        ),
        (
            ResearchSelectionArgs,
            {
                "event_page_url": "notaurl",
            },
        ),
        (
            ResearchIngestionMetadataArgs,
            {
                "ticketing_url": "notaurl",
            },
        ),
    ],
)
def test_schema_url_fields_reject_invalid_urls(args_model: type[object], payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        args_model(**payload)


def test_ingestion_metadata_rejects_non_list_user_provided_urls() -> None:
    with pytest.raises(ValidationError, match="user_provided_urls must be a list"):
        ResearchIngestionMetadataArgs(user_provided_urls="https://example.com")  # type: ignore[arg-type]
