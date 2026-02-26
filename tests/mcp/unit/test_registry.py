"""Unit tests for MCP tool registry."""

from __future__ import annotations

from local_pulse.mcp.tools.registry import TOOL_DEFINITION_SPECS, build_tool_registry


def _seed_required_env(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")


def test_registry_contains_all_v1_tools(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()
    expected = {
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.ingest.get_directives",
        "lp.ingest.validate_vision_result",
        "lp.ingest.validate_apply_request",
        "lp.drafts.list",
        "lp.drafts.get",
        "lp.drafts.create_from_input",
        "lp.drafts.update",
        "lp.media.create_upload_session",
        "lp.media.commit_upload",
        "lp.drafts.attach_media",
        "lp.drafts.save",
        "lp.ingest.apply_draft",
        "lp.ingest.get_run_status",
        "lp.links.open",
    }
    assert set(registry.keys()) == expected


def test_registry_marks_write_tools(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()
    assert registry["lp.search.events"].requires_write is False
    assert registry["lp.links.open"].requires_write is False
    assert registry["lp.ingest.get_directives"].requires_write is False
    assert registry["lp.ingest.validate_vision_result"].requires_write is True
    assert registry["lp.ingest.validate_apply_request"].requires_write is True
    assert registry["lp.drafts.list"].requires_write is True
    assert registry["lp.drafts.get"].requires_write is True
    assert registry["lp.drafts.save"].requires_write is True
    assert registry["lp.ingest.apply_draft"].requires_write is True
    assert registry["lp.ingest.get_run_status"].requires_write is True


def test_registry_uses_canonical_ingest_handlers(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()
    from local_pulse.mcp.services import tool_handlers

    assert registry["lp.ingest.get_directives"].handler is tool_handlers.ingest_get_directives_handler
    assert (
        registry["lp.ingest.validate_vision_result"].handler
        is tool_handlers.ingest_validate_vision_result_handler
    )
    assert (
        registry["lp.ingest.validate_apply_request"].handler
        is tool_handlers.ingest_validate_apply_request_handler
    )
    assert registry["lp.ingest.apply_draft"].handler is tool_handlers.ingest_apply_draft_handler
    assert registry["lp.ingest.get_run_status"].handler is tool_handlers.ingest_get_run_status_handler


def test_registry_definition_specs_are_unique() -> None:
    names = [spec.name for spec in TOOL_DEFINITION_SPECS]

    assert len(names) == len(set(names))
