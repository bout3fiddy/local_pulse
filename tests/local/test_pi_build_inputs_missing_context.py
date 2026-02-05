from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
NODE_BIN = os.getenv("NODE_BIN", "node")


@pytest.mark.integration
def test_build_inputs_allows_missing_context() -> None:
    if shutil.which(NODE_BIN) is None:
        pytest.skip(f"Node binary not found: {NODE_BIN}")

    index_path = REPO_ROOT / "apps" / "agent" / "runtime" / "dist" / "index.js"
    index_url = index_path.as_uri()
    script = (
        "import { toolRegistry } from "
        f"{json.dumps(index_url)};"
        "const result = { payload: null, error: null };"
        "try {"
        "  const payload = await toolRegistry.assemble_ingestion_metadata.execute({"
        "    eventCandidate: { candidate_type: 'event', url: 'https://example.com/event' }"
        "  });"
        "  result.payload = payload;"
        "} catch (err) {"
        "  result.error = String(err);"
        "}"
        "console.log(JSON.stringify(result));"
    )

    completed = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        env={
            **os.environ,
            "LP_REPO_ROOT": str(REPO_ROOT),
            "PYTHON_BIN": sys.executable,
        },
    )
    payload = json.loads(completed.stdout.strip() or "{}")
    assert payload.get("error") is None
    assert isinstance(payload.get("payload"), dict)
