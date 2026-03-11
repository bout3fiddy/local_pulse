"""Unit tests for the public read-only MCP tool registry."""

from local_pulse.mcp.tools.registry import TOOL_DEFINITION_SPECS, build_tool_registry


def _seed_required_env(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")


def test_registry_contains_exactly_the_public_tools(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()
    expected = {
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.ingest.get_directives",
        "lp.links.open",
    }
    assert set(registry.keys()) == expected


def test_registry_schema_exposes_name_description_and_input_schema(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()

    assert all(
        set(definition.schema().keys()) == {"name", "description", "inputSchema"}
        for definition in registry.values()
    )


def test_registry_uses_read_only_ingest_handler(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()
    from local_pulse.mcp.services import tool_handlers_ingest

    assert (
        registry["lp.ingest.get_directives"].handler
        is tool_handlers_ingest.ingest_get_directives_handler
    )


def test_registry_definition_specs_are_unique() -> None:
    names = [spec.name for spec in TOOL_DEFINITION_SPECS]

    assert len(names) == len(set(names))
