from __future__ import annotations

from pathlib import Path

PROMPT_PATH = Path("apps/agentic_gateway/prompts/agentic_input_instructions.txt")
BANNED_KEYWORDS = ("compile", "apply", "validate")


def test_agentic_prompt_exists():
    assert PROMPT_PATH.exists()


def test_agentic_prompt_avoids_banned_keywords():
    content = PROMPT_PATH.read_text(encoding="utf-8").lower()
    for keyword in BANNED_KEYWORDS:
        assert keyword not in content


def test_agentic_prompt_includes_locale_and_evidence():
    content = PROMPT_PATH.read_text(encoding="utf-8").lower()
    assert "netherlands" in content or "nl" in content
    assert "evidence" in content
