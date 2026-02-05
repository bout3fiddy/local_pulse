from __future__ import annotations

from pathlib import Path

from apps.agent.pipeline.tools import staging_tools


def test_resolve_run_id_prefix_unique(monkeypatch, tmp_path: Path) -> None:
    run_root = tmp_path / ".agentic_runs"
    run_root.mkdir()
    full_id = "f45429a5-f499-4545-8b2a-f36e185cf0e0"
    (run_root / full_id).mkdir()

    monkeypatch.setattr(staging_tools, "run_root", lambda: run_root)

    assert staging_tools._resolve_run_id_prefix("f45429a5") == full_id


def test_resolve_run_id_prefix_ambiguous(monkeypatch, tmp_path: Path) -> None:
    run_root = tmp_path / ".agentic_runs"
    run_root.mkdir()
    (run_root / "f45429a5-1111-1111-1111-111111111111").mkdir()
    (run_root / "f45429a5-2222-2222-2222-222222222222").mkdir()

    monkeypatch.setattr(staging_tools, "run_root", lambda: run_root)

    assert staging_tools._resolve_run_id_prefix("f45429a5") == "f45429a5"
