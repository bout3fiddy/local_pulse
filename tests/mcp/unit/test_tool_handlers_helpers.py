"""Focused unit tests for reusable MCP tool handler helpers."""

import os
from datetime import datetime, timezone
from uuid import UUID

import pytest

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.security.tokens import MCPPrincipal
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import VisionMediaProvenanceArgs

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.mcp.repositories import ingest_run_repository  # noqa: E402
from local_pulse.mcp.services import (  # noqa: E402
    _handler_helpers,
    ingest_policy,
    tool_handlers,
)


def _principal() -> MCPPrincipal:
    return MCPPrincipal(
        user_id="00000000-0000-0000-0000-000000000123",
        user_email="owner@example.com",
        token_id="00000000-0000-0000-0000-000000000456",
        scope="write",
    )


def test_require_pool_raises_when_database_pool_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", None)

    with pytest.raises(MCPError) as exc_info:
        _handler_helpers._require_pool()  # noqa: SLF001
    assert exc_info.value.message == "Database unavailable"


def test_require_pool_returns_database_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    marker = object()
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", marker)

    assert _handler_helpers._require_pool() is marker  # noqa: SLF001


def test_map_ingest_schema_error_handles_known_asyncpg_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _UndefinedTableError(Exception):
        pass

    class _UndefinedColumnError(Exception):
        pass

    class _NotNullViolationError(Exception):
        pass

    monkeypatch.setattr(tool_handlers.asyncpg, "UndefinedTableError", _UndefinedTableError)
    monkeypatch.setattr(tool_handlers.asyncpg, "UndefinedColumnError", _UndefinedColumnError)
    monkeypatch.setattr(tool_handlers.asyncpg, "NotNullViolationError", _NotNullViolationError)

    missing = tool_handlers._map_ingest_schema_error(_UndefinedTableError("missing"))  # noqa: SLF001
    drift = tool_handlers._map_ingest_schema_error(_UndefinedColumnError("drift"))  # noqa: SLF001
    not_null = tool_handlers._map_ingest_schema_error(  # noqa: SLF001
        _NotNullViolationError("null value in column user_id violates not-null constraint")
    )
    generic_not_null = tool_handlers._map_ingest_schema_error(  # noqa: SLF001
        _NotNullViolationError("some other constraint")
    )

    assert isinstance(missing, MCPError)
    assert "missing table mcp_ingest_runs" in missing.message
    assert isinstance(drift, MCPError)
    assert "schema mismatch detected" in drift.message
    assert isinstance(not_null, MCPError)
    assert "user_id is NOT NULL" in not_null.message
    assert isinstance(generic_not_null, MCPError)
    assert "schema mismatch detected" in generic_not_null.message


def test_raise_mapped_ingest_schema_error_raises_when_mapping_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mapped = MCPError(code=-32603, message="mapped", http_status=500)
    monkeypatch.setattr(ingest_run_repository, "_map_ingest_schema_error", lambda _exc: mapped)

    with pytest.raises(MCPError) as exc_info:
        tool_handlers._raise_mapped_ingest_schema_error(RuntimeError("boom"))  # noqa: SLF001
    assert exc_info.value.message == "mapped"


def test_require_principal_enforces_authenticated_context() -> None:
    with pytest.raises(MCPError) as exc_info:
        _handler_helpers._require_principal(ToolContext(authorization=None, principal=None))  # noqa: SLF001
    assert exc_info.value.message == "Authentication required"

    context = ToolContext(authorization="Bearer token", principal=_principal())
    assert _handler_helpers._require_principal(context).user_email == "owner@example.com"  # noqa: SLF001


def test_parse_uuid_and_handle_validates_input() -> None:
    parsed = _handler_helpers._parse_uuid("00000000-0000-0000-0000-000000000001", "draft_id")  # noqa: SLF001
    assert str(parsed) == "00000000-0000-0000-0000-000000000001"

    with pytest.raises(MCPError) as invalid_uuid:
        _handler_helpers._parse_uuid("not-a-uuid", "draft_id")  # noqa: SLF001
    assert "valid UUID" in invalid_uuid.value.message

    handle_uuid = _handler_helpers._parse_handle(  # noqa: SLF001
        "lp_upload_00000000-0000-0000-0000-000000000010",
        "lp_upload",
    )
    assert str(handle_uuid) == "00000000-0000-0000-0000-000000000010"

    with pytest.raises(MCPError) as invalid_handle:
        _handler_helpers._parse_handle("wrong_00000000-0000-0000-0000-000000000010", "lp_upload")  # noqa: SLF001
    assert "handle format is invalid" in invalid_handle.value.message


def test_json_and_row_serialization_helpers() -> None:
    created = datetime(2026, 2, 26, 12, 0, tzinfo=timezone.utc)
    updated = datetime(2026, 2, 26, 13, 0, tzinfo=timezone.utc)
    draft_row = {
        "id": UUID("00000000-0000-0000-0000-000000000011"),
        "urls": '["https://example.com"]',
        "metadata": '{"source":"unit"}',
        "created_at": created,
        "updated_at": updated,
    }
    serialized_draft = _handler_helpers._serialize_draft_row(draft_row)  # noqa: SLF001

    assert serialized_draft["id"] == "00000000-0000-0000-0000-000000000011"
    assert serialized_draft["urls"] == ["https://example.com"]
    assert serialized_draft["metadata"] == {"source": "unit"}
    assert serialized_draft["created_at"] == created.isoformat()
    assert serialized_draft["updated_at"] == updated.isoformat()
    assert "00000000-0000-0000-0000-000000000011" in serialized_draft["editor_url"]

    ingest_row = {
        "id": UUID("00000000-0000-0000-0000-000000000012"),
        "draft_id": UUID("00000000-0000-0000-0000-000000000013"),
        "poster_id": UUID("00000000-0000-0000-0000-000000000014"),
        "status": tool_handlers.RUN_STATUS_COMPILED,
        "blockers": '["b1"]',
        "created_at": created,
        "updated_at": updated,
    }
    serialized_ingest = tool_handlers._serialize_ingest_run_row(ingest_row)  # noqa: SLF001
    assert serialized_ingest["run_id"] == "00000000-0000-0000-0000-000000000012"
    assert serialized_ingest["draft_id"] == "00000000-0000-0000-0000-000000000013"
    assert serialized_ingest["poster_id"] == "00000000-0000-0000-0000-000000000014"
    assert serialized_ingest["blockers"] == ["b1"]
    assert serialized_ingest["terminal"] is True


def test_storage_suffix_and_storage_info_helpers() -> None:
    assert (
        _handler_helpers._build_storage_suffix(  # noqa: SLF001
            filename="poster.jpeg",
            content_type="image/png",
            media_type="image",
        )
        == ".jpeg"
    )
    assert (
        _handler_helpers._build_storage_suffix(  # noqa: SLF001
            filename="no-extension",
            content_type="image/png",
            media_type="image",
        )
        == ".png"
    )
    assert (
        _handler_helpers._build_storage_suffix(  # noqa: SLF001
            filename=None,
            content_type="x-unknown/x-unknown",
            media_type="video",
        )
        == ".mp4"
    )
    assert (
        _handler_helpers._build_storage_suffix(  # noqa: SLF001
            filename=None,
            content_type="application/octet-stream",
            media_type="image",
        )
        == ".bin"
    )

    assert _handler_helpers._extract_storage_size({"size": 123}) == 123  # noqa: SLF001
    assert _handler_helpers._extract_storage_size({"size": "456"}) == 456  # noqa: SLF001
    assert _handler_helpers._extract_storage_size({"metadata": {"size": "789"}}) == 789  # noqa: SLF001
    assert _handler_helpers._extract_storage_size({"metadata": {"size": "bad"}}) is None  # noqa: SLF001

    assert _handler_helpers._extract_storage_mime({"mimetype": "image/png"}) == "image/png"  # noqa: SLF001
    assert (
        _handler_helpers._extract_storage_mime({"metadata": {"mimetype": "video/mp4"}})
        == "video/mp4"
    )  # noqa: SLF001
    assert _handler_helpers._extract_storage_mime({}) is None  # noqa: SLF001


def test_directives_blockers_and_warnings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert tool_handlers._build_directives_blockers(None) == ["directives_not_loaded"]  # noqa: SLF001
    assert tool_handlers._build_directives_blockers("old") == ["directives_not_loaded"]  # noqa: SLF001
    assert (
        tool_handlers._build_directives_blockers(  # noqa: SLF001
            tool_handlers.INGEST_DIRECTIVES_VERSION,
            require_prompt_receipts=False,
        )
        == []
    )

    monkeypatch.setattr(ingest_policy, "_expected_prompt_hashes", lambda: {"system": "hash-a"})
    monkeypatch.setattr(ingest_policy, "_normalize_prompt_receipts", lambda _receipts: {})
    assert tool_handlers._build_directives_blockers(  # noqa: SLF001
        tool_handlers.INGEST_DIRECTIVES_VERSION,
        prompt_receipts=[],
    ) == ["missing_prompt_receipts"]

    monkeypatch.setattr(
        ingest_policy,
        "_normalize_prompt_receipts",
        lambda _receipts: {"system": "hash-b"},
    )
    blockers = tool_handlers._build_directives_blockers(  # noqa: SLF001
        tool_handlers.INGEST_DIRECTIVES_VERSION,
        prompt_receipts=[],
    )
    assert blockers == ["directives_profile_mismatch"]
    assert tool_handlers._build_directives_warnings(  # noqa: SLF001
        tool_handlers.INGEST_DIRECTIVES_VERSION,
        prompt_receipts=[],
    ) == ["directives_profile_mismatch"]


def test_validate_vision_result_contract_reports_blockers_and_warnings() -> None:
    screenshot_media = [
        VisionMediaProvenanceArgs(
            source_url="https://example.com/screen.png",
            retrieval_method="webpage_screenshot",
        )
    ]
    strict_result = tool_handlers._validate_vision_result_contract(  # noqa: SLF001
        vision_result={"events": []},
        media_provenance=screenshot_media,
        strict_mode=True,
    )
    assert strict_result["ok"] is False
    assert "missing_vision_events" in strict_result["blockers"]
    assert "screenshot_media_disallowed" in strict_result["blockers"]
    assert strict_result["required_fixes"]

    low_quality_media = [
        VisionMediaProvenanceArgs(
            source_url="https://example.com/asset.jpg",
            retrieval_method="other",
        )
    ]
    non_strict_result = tool_handlers._validate_vision_result_contract(  # noqa: SLF001
        vision_result={"events": [{"title": "Event"}]},
        media_provenance=low_quality_media,
        strict_mode=False,
    )
    assert non_strict_result["blockers"] == []
    assert non_strict_result["warnings"] == ["vision_source_not_event_related"]


def test_datetime_hint_and_media_spec_helpers() -> None:
    assert (
        tool_handlers._normalize_iso_datetime_hint("2026-03-01T20:00:00Z") == "2026-03-01T20:00:00Z"
    )  # noqa: SLF001
    assert tool_handlers._normalize_iso_datetime_hint("not-a-date") is None  # noqa: SLF001

    assert tool_handlers._safe_poster_id_from_metadata({"poster_id": "bad"}) is None  # noqa: SLF001
    assert (
        tool_handlers._safe_poster_id_from_metadata(  # noqa: SLF001
            {"poster_id": "00000000-0000-0000-0000-000000000015"}
        )
        == "00000000-0000-0000-0000-000000000015"
    )

    specs = tool_handlers._build_prepare_media_specs(  # noqa: SLF001
        media_rows=[
            {
                "storage_path": "r2://drafts/owner/a.jpg",
                "media_type": "unknown",
                "sort_order": "oops",
                "is_primary": False,
            },
            {
                "storage_path": "",
                "media_type": "video",
                "sort_order": 2,
                "is_primary": True,
            },
        ],
        draft_row={"image_storage_path": ""},
    )
    assert len(specs) == 1
    assert specs[0].media_type == "image"
    assert specs[0].sort_order == 0
    assert specs[0].is_primary is True

    legacy_specs = tool_handlers._build_prepare_media_specs(  # noqa: SLF001
        media_rows=[],
        draft_row={"image_storage_path": "r2://drafts/owner/legacy.jpg"},
    )
    assert len(legacy_specs) == 1
    assert legacy_specs[0].is_primary is True
