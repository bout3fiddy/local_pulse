from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def test_pi_tool_schemas_are_json_schema() -> None:
    node_bin = shutil.which("node")
    assert node_bin, "node is required to validate pi agent tool schemas"

    repo_root = Path(__file__).resolve().parents[2]
    script = repo_root / "apps" / "agent" / "runtime" / "dist" / "scripts" / "validate-tool-schemas.js"
    result = subprocess.run(
        [node_bin, str(script)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, (
        "Pi agent tool schemas must be JSON Schema objects.\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )
