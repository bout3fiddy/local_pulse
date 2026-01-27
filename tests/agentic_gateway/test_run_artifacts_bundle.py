from __future__ import annotations

import io
from zipfile import ZipFile

import pytest

from apps.agentic_gateway.util import run_artifacts


def test_build_debug_bundle_includes_allowed_files(tmp_path, monkeypatch):
    monkeypatch.setattr(run_artifacts, "repo_root", lambda: tmp_path)
    run_dir = run_artifacts.ensure_run_dir("run-123")
    (run_dir / "ingest_request.json").write_text("{}", encoding="utf-8")
    (run_dir / "events.jsonl").write_text("{}\n", encoding="utf-8")
    (run_dir / "notes.txt").write_text("ok", encoding="utf-8")
    (run_dir / "image.jpg").write_text("binary", encoding="utf-8")

    bundle = run_artifacts.build_debug_bundle(run_dir)

    with ZipFile(io.BytesIO(bundle)) as archive:
        names = set(archive.namelist())

    assert "ingest_request.json" in names
    assert "events.jsonl" in names
    assert "notes.txt" in names
    assert "image.jpg" not in names


def test_build_debug_bundle_rejects_outside_root(tmp_path):
    with pytest.raises(ValueError):
        run_artifacts.build_debug_bundle(tmp_path)
