from __future__ import annotations

from pathlib import Path


def test_content_script_send_message_guard() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    dist_script = repo_root / "apps" / "agent" / "extension" / "dist" / "content-script.js"
    source_script = repo_root / "apps" / "agent" / "extension" / "src" / "content-script.ts"
    content_script = dist_script if dist_script.exists() else source_script
    source = content_script.read_text(encoding="utf-8")

    assert "getRuntimeApi" in source
    assert "Extension runtime unavailable" in source
