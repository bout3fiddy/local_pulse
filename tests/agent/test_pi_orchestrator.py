from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from apps.agent.pipeline.pi_orchestrator import run_pi_agent
from apps.agent.settings import AgenticGatewaySettings
from apps.agent.util import run_artifacts


def _write_stub_runner(path: Path) -> None:
    path.write_text(
        """
import json
import os
from pathlib import Path

run_id = os.environ.get("RUN_ID")
repo_root = Path(os.environ.get("LP_REPO_ROOT", "."))
run_dir = repo_root / ".agentic_runs" / run_id
run_dir.mkdir(parents=True, exist_ok=True)

payload = {"user_provided_urls": ["https://example.com"]}
trace = {"queries": {"event": ["example"]}, "selected": {}, "scrape_urls": [], "evidence_highlights": []}

(run_dir / "inputs.json").write_text(json.dumps(payload), encoding="utf-8")
(run_dir / "agentic_trace.json").write_text(json.dumps(trace), encoding="utf-8")

print(json.dumps({"status": "ok"}))
""",
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_run_pi_agent_writes_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_artifacts, "repo_root", lambda: tmp_path)

    stub_runner = tmp_path / "runner_stub.py"
    _write_stub_runner(stub_runner)

    settings = AgenticGatewaySettings(
        openrouter_local_agent_key="test-key",
        pi_provider="openrouter",
        pi_agent_bin=sys.executable,
        pi_agent_script=str(stub_runner),
    )

    result = await run_pi_agent(
        run_id="run-123",
        file_bytes=b"fake",
        filename="poster.jpg",
        content_type="image/jpeg",
        metadata={"post_url": "https://example.com"},
        user_provided_urls=["https://example.com"],
        location_hint=None,
        venue_place_id=None,
        extra_context=None,
        ticketing_url=None,
        overrides=None,
        settings=settings,
    )

    assert result.payload["user_provided_urls"] == ["https://example.com"]

    run_dir = run_artifacts.run_root() / "run-123"
    assert (run_dir / "inputs.json").exists()
    assert (run_dir / "agentic_trace.json").exists()
    assert (run_dir / "pi_stdout.txt").exists()
    assert json.loads((run_dir / "inputs.json").read_text(encoding="utf-8"))["user_provided_urls"]
