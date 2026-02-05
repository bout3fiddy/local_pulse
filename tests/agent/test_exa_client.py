from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from apps.agent.search.exa_client import (
    ExaHighlightConfig,
    ExaSearchResult,
    build_contents_payload,
    build_search_payload,
    exa_search,
)
from apps.agent.search.overrides import SearchOverrides
from apps.agent.search.ranking import candidates_from_exa
from apps.agent.settings import AgenticGatewaySettings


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


class DummyAsyncClient:
    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = responses
        self.requests: list[dict[str, object]] = []

    async def post(
        self,
        url: str,
        *,
        json: dict[str, object],
        headers: dict[str, str],
    ) -> httpx.Response:
        self.requests.append({"url": url, "json": json, "headers": headers})
        return self.responses.pop(0)

    async def __aenter__(self) -> "DummyAsyncClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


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


@pytest.mark.asyncio
async def test_exa_search_fallbacks_on_400() -> None:
    settings = AgenticGatewaySettings(
        exa_api_key="test-key",
        exa_base_url="https://api.exa.ai",
        exa_search_type="auto",
        exa_num_results=6,
        exa_user_location=None,
        exa_highlight_sentences=2,
        exa_highlights_per_url=1,
        exa_livecrawl="always",
        exa_livecrawl_timeout_ms=12000,
        exa_timeout_seconds=10.0,
        exa_text_max_chars=5000,
    )
    overrides = SearchOverrides(exa_user_location="Utrecht, Netherlands")
    request = httpx.Request("POST", "https://api.exa.ai/search")
    responses = [
        httpx.Response(400, request=request, json={"error": "bad"}),
        httpx.Response(200, request=request, json={"results": []}),
    ]
    dummy_client = DummyAsyncClient(responses)

    with (
        patch("apps.agent.search.exa_client.async_http_client", return_value=dummy_client),
        patch("apps.agent.search.exa_client.record_search_metrics", new=AsyncMock()),
    ):
        response = await exa_search("test query", settings=settings, overrides=overrides)

    assert response.results == []
    assert len(dummy_client.requests) == 2
    assert "userLocation" in dummy_client.requests[0]["json"]
    assert "highlights" in dummy_client.requests[0]["json"]
    assert "userLocation" not in dummy_client.requests[1]["json"]
    assert "highlights" not in dummy_client.requests[1]["json"]


def test_candidates_from_exa_normalizes_domain() -> None:
    results = [ExaSearchResult(url="https://www.example.com/test", title="Example")]
    candidates = candidates_from_exa(results, "event")
    assert candidates[0].domain == "example.com"
    assert candidates[0].source == "exa"
