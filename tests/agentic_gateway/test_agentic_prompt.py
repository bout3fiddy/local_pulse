from __future__ import annotations

from pathlib import Path

PROMPT_PATH = Path("apps/agentic_gateway/prompts/agentic_input_instructions.txt")
BANNED_KEYWORDS = ("compile", "apply", "validate")
REQUIRED_TOOL_NAMES = (
    "vision_analyze",
    "search_exa",
    "rank_candidates",
    "scrape_websites",
    "build_inputs",
)


def test_agentic_prompt_exists():
    assert PROMPT_PATH.exists()


def test_agentic_prompt_avoids_banned_keywords():
    content = PROMPT_PATH.read_text(encoding="utf-8").lower()
    for keyword in BANNED_KEYWORDS:
        assert keyword not in content


def test_agentic_prompt_includes_locale_and_evidence():
    content = PROMPT_PATH.read_text(encoding="utf-8").lower()
    assert "location" in content
    assert "evidence" in content


def test_agentic_prompt_lists_tools_and_examples():
    content = PROMPT_PATH.read_text(encoding="utf-8").lower()
    for tool_name in REQUIRED_TOOL_NAMES:
        assert tool_name in content
    assert "example tool calls" in content
