from __future__ import annotations

from pathlib import Path


def test_runner_tool_execute_signature() -> None:
    runner_path = Path(__file__).resolve().parents[2] / "apps/agentic_gateway/agent/src/runner.js"
    source = runner_path.read_text(encoding="utf-8")
    assert "execute: async (_toolCallId, input)" in source
