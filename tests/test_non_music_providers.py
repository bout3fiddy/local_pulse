"""Tests for non-music enrichment providers."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from apps.enrichment.services import non_music_providers
from apps.enrichment.services.non_music_providers import (
    EventPlatformEnrichmentProvider,
    InstagramEnrichmentProvider,
    WebsiteMetadataEnrichmentProvider,
    WikipediaEnrichmentProvider,
)


class DummyAsyncClient:
    def __init__(self, response: httpx.Response) -> None:
        self._response = response

    async def get(self, url: str) -> httpx.Response:
        return self._response


class DummyAsyncContext:
    def __init__(self, response: httpx.Response) -> None:
        self._response = response

    async def __aenter__(self) -> DummyAsyncClient:
        return DummyAsyncClient(self._response)

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: Any | None,
    ) -> bool:
        return False


@pytest.mark.asyncio
async def test_website_metadata_provider_extracts_meta(monkeypatch: pytest.MonkeyPatch) -> None:
    html = """
    <html>
      <head>
        <meta property="og:title" content="Local Collective" />
        <meta name="description" content="Community organizers and hosts." />
      </head>
      <body></body>
    </html>
    """
    response = httpx.Response(
        200,
        text=html,
        request=httpx.Request("GET", "https://example.com"),
    )

    monkeypatch.setattr(
        non_music_providers,
        "async_http_client",
        lambda timeout: DummyAsyncContext(response),
    )

    provider = WebsiteMetadataEnrichmentProvider(timeout=1.0)
    entity = {
        "name": "Local Collective",
        "entity_type": "organization",
        "known_urls": {"website": "https://example.com"},
    }

    result = await provider.enrich(entity)

    assert result is not None
    assert result.provider_data["title"] == "Local Collective"
    assert "community organizers" in result.provider_data["description"].lower()


@pytest.mark.asyncio
async def test_instagram_provider_returns_url() -> None:
    provider = InstagramEnrichmentProvider()
    entity = {
        "name": "Community Group",
        "entity_type": "organization",
        "known_urls": {"instagram": "https://instagram.com/community"},
    }

    result = await provider.enrich(entity)

    assert result is not None
    assert result.provider_data["url"] == "https://instagram.com/community"


@pytest.mark.asyncio
async def test_event_platform_provider_detects_domain() -> None:
    provider = EventPlatformEnrichmentProvider()
    entity = {
        "name": "Event Org",
        "entity_type": "organization",
        "known_urls": {"ticket": "https://eventbrite.com/e/test"},
    }

    result = await provider.enrich(entity)

    assert result is not None
    assert result.provider_data["platform"] == "eventbrite"


@pytest.mark.asyncio
async def test_wikipedia_provider_returns_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    response = httpx.Response(
        200,
        json={
            "extract": "Sample summary text.",
            "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Test"}},
        },
        request=httpx.Request("GET", "https://en.wikipedia.org/api/rest_v1/page/summary/Test"),
    )

    monkeypatch.setattr(
        non_music_providers,
        "async_http_client",
        lambda timeout: DummyAsyncContext(response),
    )

    provider = WikipediaEnrichmentProvider(api_url="https://en.wikipedia.org/api/rest_v1/page/summary")
    entity = {"name": "Test", "entity_type": "organization"}

    result = await provider.enrich(entity)

    assert result is not None
    assert "Sample summary" in result.description


def test_wikipedia_provider_skips_musical_entities() -> None:
    provider = WikipediaEnrichmentProvider(api_url="https://en.wikipedia.org/api/rest_v1/page/summary")

    assert provider.can_enrich("musical_performer") is False
