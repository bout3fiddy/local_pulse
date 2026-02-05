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
def test_classify_tool_errors() -> None:
    if shutil.which(NODE_BIN) is None:
        pytest.skip(f"Node binary not found: {NODE_BIN}")

    runner_path = REPO_ROOT / "apps" / "agent" / "runtime" / "dist" / "runner.js"
    runner_url = runner_path.as_uri()
    script = (
        "import { classifyToolError } from "
        f"{json.dumps(runner_url)};"
        "const schemaErr = new Error('[{\"path\":[\"context\"],\"message\":\"required\"}]');"
        "schemaErr.name = 'SchemaValidationError';"
        "const statusErr = new Error('HttpStatusError: Exa search: HTTP 503');"
        "const configErr = new Error('OpenRouterConfigurationError: missing key');"
        "const result = {"
        "  schema: classifyToolError(schemaErr),"
        "  status: classifyToolError(statusErr),"
        "  config: classifyToolError(configErr)"
        "};"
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
    schema = payload.get("schema", {})
    status = payload.get("status", {})
    config = payload.get("config", {})

    assert schema.get("type") == "tool_validation_error"
    assert schema.get("retryable") is False
    assert status.get("retryable") is True
    assert status.get("statusCode") == 503
    assert config.get("retryable") is False
