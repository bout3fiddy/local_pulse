from __future__ import annotations

import pytest

from apps.agentic_gateway.search.exa_client import (
    ExaHighlightConfig,
    ExaSearchResult,
    build_contents_payload,
    build_search_payload,
)
from apps.agentic_gateway.search.ranking import candidates_from_exa
from apps.agentic_gateway.settings import AgenticGatewaySettings


def _settings() -> AgenticGatewaySettings:
    return AgenticGatewaySettings(
        exa_api_key="test-key",
        exa_base_url="https://api.exa.ai",
        exa_search_type="auto",
        exa_num_results=5,
        exa_user_location="NL",
        exa_highlight_sentences=2,
        exa_highlights_per_url=1,
        exa_livecrawl="always",
        exa_livecrawl_timeout_ms=12000,
        exa_timeout_seconds=10.0,
        exa_text_max_chars=5000,
    )


def test_build_search_payload_defaults() -> None:
    settings = _settings()
    highlights = ExaHighlightConfig(num_sentences=2, highlights_per_url=1, query="event")
    payload = build_search_payload(
        "test query",
        settings=settings,
        highlights=highlights,
        include_text=True,
        include_domains=["example.com"],
        exclude_domains=["spam.com"],
    )

    assert payload["query"] == "test query"
    assert payload["type"] == "auto"
    assert payload["numResults"] == 5
    assert payload["userLocation"] == "NL"
    assert payload["includeDomains"] == ["example.com"]
    assert payload["excludeDomains"] == ["spam.com"]
    assert payload["text"]["maxCharacters"] == 5000
    assert payload["highlights"]["numSentences"] == 2
    assert payload["highlights"]["highlightsPerUrl"] == 1
    assert payload["highlights"]["query"] == "event"


def test_build_search_payload_requires_query() -> None:
    settings = _settings()
    with pytest.raises(ValueError):
        build_search_payload(" ", settings=settings)


def test_build_contents_payload_defaults() -> None:
    settings = _settings()
    highlights = ExaHighlightConfig(num_sentences=3, highlights_per_url=2)
    payload = build_contents_payload(
        ["https://example.com"],
        settings=settings,
        highlights=highlights,
        include_text=True,
        livecrawl="always",
        livecrawl_timeout_ms=9000,
        subpages=5,
        subpage_target=["tickets"],
    )

    assert payload["ids"] == ["https://example.com"]
    assert payload["text"]["maxCharacters"] == 5000
    assert payload["highlights"]["numSentences"] == 3
    assert payload["highlights"]["highlightsPerUrl"] == 2
    assert payload["livecrawl"] == "always"
    assert payload["livecrawlTimeout"] == 9000
    assert payload["subpages"] == 5
    assert payload["subpageTarget"] == ["tickets"]


def test_build_contents_payload_requires_urls() -> None:
    settings = _settings()
    with pytest.raises(ValueError):
        build_contents_payload([], settings=settings)


def test_candidates_from_exa_normalizes_domain() -> None:
    results = [ExaSearchResult(url="https://www.example.com/test", title="Example")]
    candidates = candidates_from_exa(results, "event")
    assert candidates[0].domain == "example.com"
    assert candidates[0].source == "exa"
