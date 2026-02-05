from __future__ import annotations

import re
from pathlib import Path


def test_pi_tool_registry_parameters_present() -> None:
    registry_path = (
        Path(__file__).resolve().parents[2]
        / "apps"
        / "agent"
        / "runtime"
        / "src"
        / "tools"
        / "registry.ts"
    )
    source = registry_path.read_text(encoding="utf-8")
    assert "toolRegistry" in source

    parameters_entries = re.findall(r"\bparameters\s*:", source)
    assert len(parameters_entries) >= 5, "Expected parameters defined for each tool"


def test_pi_tool_registry_cli_json_extraction() -> None:
    registry_path = (
        Path(__file__).resolve().parents[2]
        / "apps"
        / "agent"
        / "runtime"
        / "src"
        / "tools"
        / "registry.ts"
    )
    source = registry_path.read_text(encoding="utf-8")
    assert "extractJsonPayload" in source
    assert "stripAnsi" in source
    assert "resolve(extractJsonPayload" in source
