from __future__ import annotations

from pathlib import Path


def test_content_script_send_message_guard() -> None:
    content_script = (
        Path(__file__).resolve().parents[2]
        / "apps"
        / "agent"
        / "extension"
        / "dist"
        / "content-script.js"
    )
    source = content_script.read_text(encoding="utf-8")

    assert "getRuntimeApi" in source
    assert "Extension runtime unavailable" in source
