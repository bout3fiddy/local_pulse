from __future__ import annotations

import re
from pathlib import Path

from apps.agent.settings import DEFAULT_PI_MODEL, AgenticGatewaySettings


def test_pi_default_model_is_known_good(monkeypatch) -> None:
    # Ensure env doesn't override defaults during the test.
    monkeypatch.delenv("PI_MODEL", raising=False)

    settings = AgenticGatewaySettings()
    assert settings.pi_model == "gpt-5.2"
    assert settings.pi_model == DEFAULT_PI_MODEL


def test_pi_default_model_is_consistent_across_python_ts_and_docs() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    runner_path = repo_root / "apps/agent/runtime/src/runner.ts"
    readme_path = repo_root / "apps/agent/README.md"

    runner_text = runner_path.read_text(encoding="utf-8")
    readme_text = readme_path.read_text(encoding="utf-8")

    # TS runner must default to the same known-good model ID.
    match = re.search(r"const\s+DEFAULT_MODEL\s*=\s*['\"]([^'\"]+)['\"]\s*;", runner_text)
    assert match, "Could not find DEFAULT_MODEL in apps/agent/runtime/src/runner.ts"
    assert match.group(1) == "gpt-5.2"

    # Docs should not reference the known-bad default.
    assert "gpt-5.3-codex" not in readme_text
    assert "PI_MODEL=gpt-5.2" in readme_text
