from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEST_DIR = REPO_ROOT / "storage" / "posters" / "test"
NODE_BIN = os.getenv("NODE_BIN", "node")

load_dotenv()


@pytest.mark.integration
def test_pi_tool_vision_analyze_manual() -> None:
    if os.getenv("RUN_PI_VISION_TOOL_INTEGRATION") != "1":
        pytest.skip("Set RUN_PI_VISION_TOOL_INTEGRATION=1 to run paid vision tool test.")
    if not os.getenv("OPENROUTER_LOCAL_AGENT_KEY"):
        pytest.skip("OPENROUTER_LOCAL_AGENT_KEY not set.")
    if shutil.which(NODE_BIN) is None:
        pytest.skip(f"Node binary not found: {NODE_BIN}")

    test_dir = Path(os.getenv("AGENTIC_VISION_TEST_DIR", str(DEFAULT_TEST_DIR)))
    if not test_dir.exists():
        pytest.skip(f"Vision test dir not found: {test_dir}")

    image_path = next(
        (path for path in test_dir.iterdir() if path.suffix.lower() in {".png", ".jpg", ".jpeg"}),
        None,
    )
    if not image_path:
        pytest.skip(f"No test images found in {test_dir}")

    payload = {"imagePath": str(image_path)}
    payload_json = json.dumps(payload)
    registry_path = (
        REPO_ROOT / "apps" / "agentic_gateway" / "agent" / "src" / "tools" / "registry.js"
    )
    registry_url = registry_path.as_uri()

    script = (
        "import { toolRegistry } from "
        f"{json.dumps(registry_url)};"
        f"const payload = {payload_json};"
        "const result = await toolRegistry.vision_analyze.execute(payload);"
        "console.log(JSON.stringify(result));"
    )

    env = os.environ.copy()
    env["LP_REPO_ROOT"] = str(REPO_ROOT)
    env["PYTHON_BIN"] = sys.executable

    completed = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )

    output = completed.stdout.strip()
    assert output, "No output from vision tool"
    result = json.loads(output)
    if not result.get("success"):
        message = str(result.get("error", ""))
        if "No endpoints found that support image input" in message:
            raise AssertionError(
                "PI_MODEL does not support image input. Set PI_MODEL to a multimodal model."
            )
    assert result.get("success") is True
