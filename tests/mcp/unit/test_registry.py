"""Unit tests for MCP tool registry."""

from __future__ import annotations

from apps.mcp.tools.registry import build_tool_registry


def test_registry_contains_all_v1_tools() -> None:
    registry = build_tool_registry()
    expected = {
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.drafts.list",
        "lp.drafts.create_from_input",
        "lp.drafts.update",
        "lp.media.create_upload_session",
        "lp.media.commit_upload",
        "lp.drafts.attach_media",
        "lp.drafts.save",
        "lp.links.open",
    }
    assert set(registry.keys()) == expected


def test_registry_marks_write_tools() -> None:
    registry = build_tool_registry()
    assert registry["lp.search.events"].requires_write is False
    assert registry["lp.links.open"].requires_write is False
    assert registry["lp.drafts.list"].requires_write is True
    assert registry["lp.drafts.save"].requires_write is True
