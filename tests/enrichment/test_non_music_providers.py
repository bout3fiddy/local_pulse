"""Tests for non-music enrichment providers."""


import httpx
import pytest

from local_pulse.pipeline.enrichment.services import non_music_provider_common
from local_pulse.pipeline.enrichment.services.non_music_providers import (
    EventPlatformEnrichmentProvider,
    InstagramEnrichmentProvider,
    WebsiteMetadataEnrichmentProvider,
    WikipediaEnrichmentProvider,
)
from local_pulse.shared.url_validator import URLValidationError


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

    async def mock_safe_fetch(url: str, **kwargs: object) -> httpx.Response:
        return response

    monkeypatch.setattr(
        non_music_provider_common,
        "shared_async_safe_fetch",
        mock_safe_fetch,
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
async def test_website_metadata_provider_handles_ssrf_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that URLValidationError (SSRF protection) is handled gracefully."""

    async def mock_safe_fetch_raises(url: str, **kwargs: object) -> httpx.Response:
        raise URLValidationError("URL points to a restricted IP address")

    monkeypatch.setattr(
        non_music_provider_common,
        "shared_async_safe_fetch",
        mock_safe_fetch_raises,
    )

    provider = WebsiteMetadataEnrichmentProvider(timeout=1.0)
    entity = {
        "name": "Malicious Entity",
        "entity_type": "organization",
        "known_urls": {"website": "http://169.254.169.254/latest/meta-data/"},
    }

    result = await provider.enrich(entity)

    # Should return None gracefully, not raise an exception
    assert result is None


@pytest.mark.asyncio
async def test_website_metadata_provider_reraises_unknown_fetch_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_safe_fetch_raises(url: str, **kwargs: object) -> httpx.Response:
        raise RuntimeError("unexpected fetch failure")

    monkeypatch.setattr(
        non_music_provider_common,
        "shared_async_safe_fetch",
        mock_safe_fetch_raises,
    )

    provider = WebsiteMetadataEnrichmentProvider(timeout=1.0)
    entity = {
        "name": "Unexpected Failure Entity",
        "entity_type": "organization",
        "known_urls": {"website": "https://example.com"},
    }

    with pytest.raises(RuntimeError, match="unexpected fetch failure"):
        await provider.enrich(entity)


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

    async def mock_safe_fetch(url: str, **kwargs: object) -> httpx.Response:
        return response

    monkeypatch.setattr(
        non_music_provider_common,
        "shared_async_safe_fetch",
        mock_safe_fetch,
    )

    provider = WikipediaEnrichmentProvider(
        api_url="https://en.wikipedia.org/api/rest_v1/page/summary"
    )
    entity = {"name": "Test", "entity_type": "organization"}

    result = await provider.enrich(entity)

    assert result is not None
    assert "Sample summary" in result.description


@pytest.mark.asyncio
async def test_wikipedia_provider_handles_ssrf_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify that URLValidationError (SSRF protection) is handled gracefully for Wikipedia."""

    async def mock_safe_fetch_raises(url: str, **kwargs: object) -> httpx.Response:
        raise URLValidationError("URL points to a restricted IP address")

    monkeypatch.setattr(
        non_music_provider_common,
        "shared_async_safe_fetch",
        mock_safe_fetch_raises,
    )

    provider = WikipediaEnrichmentProvider(
        api_url="https://en.wikipedia.org/api/rest_v1/page/summary"
    )
    entity = {"name": "Test Entity", "entity_type": "organization"}

    result = await provider.enrich(entity)

    # Should return None gracefully, not raise an exception
    assert result is None


@pytest.mark.asyncio
async def test_wikipedia_provider_reraises_unknown_fetch_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_safe_fetch_raises(url: str, **kwargs: object) -> httpx.Response:
        raise RuntimeError("unexpected wikipedia failure")

    monkeypatch.setattr(
        non_music_provider_common,
        "shared_async_safe_fetch",
        mock_safe_fetch_raises,
    )

    provider = WikipediaEnrichmentProvider(
        api_url="https://en.wikipedia.org/api/rest_v1/page/summary"
    )
    entity = {"name": "Test Entity", "entity_type": "organization"}

    with pytest.raises(RuntimeError, match="unexpected wikipedia failure"):
        await provider.enrich(entity)


def test_wikipedia_provider_skips_musical_entities() -> None:
    provider = WikipediaEnrichmentProvider(
        api_url="https://en.wikipedia.org/api/rest_v1/page/summary"
    )

    assert provider.can_enrich("musical_performer") is False


def test_wikipedia_not_in_description_priority() -> None:
    """Wikipedia must not be in the production description priority chain.

    Ambiguous name-only lookups (e.g. "Lesse" → river instead of artist)
    polluted public entity descriptions. Wikipedia is disabled until
    stronger matching/corroboration is implemented.
    """
    from local_pulse.pipeline.enrichment.services.entity_enrichment_runner import (
        DESCRIPTION_PROVIDER_PRIORITY,
    )

    assert "wikipedia" not in DESCRIPTION_PROVIDER_PRIORITY


def test_wikipedia_not_registered_in_production_wiring() -> None:
    """Wikipedia provider must not be registered in production wiring.

    Regression guard: the provider was removed from deep_enrichment_wiring
    because name-only Wikipedia lookups are too ambiguous for public entity
    descriptions.
    """
    import ast
    from pathlib import Path

    wiring_path = Path(__file__).resolve().parents[2] / (
        "src/local_pulse/pipeline/enrichment/wiring/deep_enrichment_wiring.py"
    )
    source = wiring_path.read_text()
    tree = ast.parse(source)

    # Check that WikipediaEnrichmentProvider is not instantiated anywhere
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = None
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            assert name != "WikipediaEnrichmentProvider", (
                "WikipediaEnrichmentProvider must not be instantiated in production wiring"
            )
