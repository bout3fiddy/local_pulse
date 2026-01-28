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
def test_pi_tool_input_normalization() -> None:
    if shutil.which(NODE_BIN) is None:
        pytest.skip(f"Node binary not found: {NODE_BIN}")

    runner_path = REPO_ROOT / "apps" / "agentic_gateway" / "agent" / "src" / "runner.js"
    runner_url = runner_path.as_uri()
    script = (
        "import { normalizeToolInput } from "
        f"{json.dumps(runner_url)};"
        "const result = { parsed: null, error: null };"
        "result.parsed = normalizeToolInput('{\"query\":\"hello\"}');"
        "try { normalizeToolInput('not-json'); } catch (err) { result.error = err.message; }"
        "console.log(JSON.stringify(result));"
    )

    completed = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "LP_REPO_ROOT": str(REPO_ROOT)},
    )
    payload = json.loads(completed.stdout.strip() or "{}")
    assert payload.get("parsed") == {"query": "hello"}
    assert payload.get("error") == "Tool arguments must be a JSON object."
