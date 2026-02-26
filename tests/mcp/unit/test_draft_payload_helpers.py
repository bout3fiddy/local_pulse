"""Tests for draft payload helper utilities."""

import json

from local_pulse.mcp.services.draft_payload_helpers import build_draft_update_payload
from local_pulse.mcp.tools.schemas import DraftSaveArgs, DraftUpdateArgs


def test_build_draft_update_payload_serializes_all_update_fields() -> None:
    validated_statuses: list[str] = []

    args = DraftUpdateArgs(
        draft_id="00000000-0000-0000-0000-000000000001",
        urls=["https://example.com/event"],
        ticket_url="https://tickets.example.com",
        location_hint="Utrecht",
        extra_context="night event",
        status="processing",
        error_message="none",
        metadata={"source": "unit"},
    )

    payload = build_draft_update_payload(
        args,
        validate_status=lambda status: validated_statuses.append(status),
    )

    assert validated_statuses == ["processing"]
    assert json.loads(payload["urls"]) == ["https://example.com/event"]
    assert payload["ticket_url"] == "https://tickets.example.com"
    assert payload["location_hint"] == "Utrecht"
    assert payload["extra_context"] == "night event"
    assert payload["status"] == "processing"
    assert payload["error_message"] == "none"
    assert json.loads(payload["metadata"]) == {"source": "unit"}


def test_build_draft_update_payload_handles_save_args_without_optional_fields() -> None:
    args = DraftSaveArgs(
        draft_id="00000000-0000-0000-0000-000000000002",
        status=None,
        error_message=None,
        metadata=None,
    )

    payload = build_draft_update_payload(args, validate_status=lambda _status: None)

    assert payload == {}
