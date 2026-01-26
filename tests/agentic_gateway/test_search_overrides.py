from __future__ import annotations

import pytest

from apps.agentic_gateway.search.overrides import SearchOverrides, resolve_overrides
from apps.agentic_gateway.settings import AgenticGatewaySettings


def _settings() -> AgenticGatewaySettings:
    return AgenticGatewaySettings(
        exa_api_key="test",
        exa_search_type="auto",
        exa_num_results=8,
        exa_user_location="NL",
        exa_highlight_sentences=3,
        exa_highlights_per_url=2,
        exa_livecrawl="always",
        exa_livecrawl_timeout_ms=12000,
        exa_text_max_chars=8000,
        exa_contents_subpages=5,
        exa_contents_subpage_target=["tickets"],
        exa_contents_include_summary=False,
    )


def test_resolve_overrides_applies_values() -> None:
    settings = _settings()
    overrides = SearchOverrides(
        exa_num_results=3,
        exa_user_location="DE",
        exa_text_max_chars=4000,
        exa_contents_include_summary=True,
    )

    resolved = resolve_overrides(settings, overrides)
    assert resolved.num_results == 3
    assert resolved.user_location == "DE"
    assert resolved.text_max_chars == 4000
    assert resolved.contents_include_summary is True
    assert resolved.search_type == "auto"


def test_override_validation_rejects_blank_location() -> None:
    with pytest.raises(ValueError):
        SearchOverrides(exa_user_location=" ")
