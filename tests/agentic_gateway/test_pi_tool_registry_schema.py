from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
NODE_BIN = os.getenv("NODE_BIN", "node")


@pytest.mark.integration
def test_pi_tool_registry_parameters_present() -> None:
    if shutil.which(NODE_BIN) is None:
        pytest.skip(f"Node binary not found: {NODE_BIN}")

    registry_path = (
        REPO_ROOT / "apps" / "agentic_gateway" / "agent" / "src" / "tools" / "registry.js"
    )
    registry_url = registry_path.as_uri()
    script = (
        "import { toolRegistry } from "
        f"{json.dumps(registry_url)};"
        "const missing = [];"
        "for (const [name, tool] of Object.entries(toolRegistry)) {"
        "  if (!tool || typeof tool.parameters !== 'object' || Array.isArray(tool.parameters)) {"
        "    missing.push(name);"
        "  }"
        "}"
        "console.log(JSON.stringify({ missing }));"
    )

    completed = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "LP_REPO_ROOT": str(REPO_ROOT)},
    )
    payload = json.loads(completed.stdout.strip() or "{}")
    missing = payload.get("missing", [])
    assert not missing, f"Tool registry missing parameters for: {', '.join(missing)}"
