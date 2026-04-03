"""Unit tests for the public read-only MCP tool registry."""

from local_pulse.mcp.tools.registry import TOOL_DEFINITIONS, build_tool_registry


def _seed_required_env(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")


def test_registry_contains_exactly_the_public_tools(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()
    expected = {
        "localpulse.search.events",
        "localpulse.events.get_summary",
        "localpulse.events.get_detail",
    }
    assert set(registry.keys()) == expected


def test_registry_schema_exposes_name_description_and_input_schema(monkeypatch) -> None:
    _seed_required_env(monkeypatch)
    registry = build_tool_registry()

    assert all(
        set(definition.schema().keys()) == {"name", "description", "inputSchema"}
        for definition in registry.values()
    )


def test_registry_definition_names_are_unique() -> None:
    names = [defn.name for defn in TOOL_DEFINITIONS]

    assert len(names) == len(set(names))
