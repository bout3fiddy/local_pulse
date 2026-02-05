from __future__ import annotations

from apps.agent.prompts.system import build_system_prompt

REQUIRED_TOOL_NAMES = (
    "vision_analyze",
    "search_exa_batch",
    "search_exa",
    "rank_candidates",
    "rank_candidates_batch",
    "scrape_websites",
    "assemble_ingestion_metadata",
    "validate_inputs",
)


def test_system_prompt_exists() -> None:
    assert build_system_prompt()


def test_system_prompt_includes_location_and_evidence() -> None:
    content = build_system_prompt().lower()
    assert "location" in content
    assert "evidence" in content


def test_system_prompt_lists_required_tools() -> None:
    content = build_system_prompt().lower()
    for tool_name in REQUIRED_TOOL_NAMES:
        assert tool_name in content


def test_system_prompt_requires_final_assemble_call() -> None:
    content = build_system_prompt().lower()
    assert "final action" in content
    assert "assemble_ingestion_metadata" in content
