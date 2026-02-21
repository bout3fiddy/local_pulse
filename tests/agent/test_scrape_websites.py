from __future__ import annotations

import importlib

import httpx
import pytest

from apps.agent.pipeline import scrape_websites
from apps.pipeline.enrichment.scrapers.website_scraper import ScrapeBatchResult

fastapi = importlib.import_module("fastapi")
if not hasattr(fastapi, "Header"):
    pytest.skip("fastapi package missing Header in this environment", allow_module_level=True)


async def _fake_fetch(url: str) -> httpx.Response:
    request = httpx.Request("GET", url)
    return httpx.Response(
        200,
        request=request,
        content=b"<html><body><p>Test event listing</p></body></html>",
    )


async def _fail_fetch(url: str) -> httpx.Response:  # pragma: no cover - should not be called
    raise AssertionError(f"Unexpected fetch for {url}")


async def test_scrape_websites_structured_fallback(monkeypatch) -> None:
    monkeypatch.setattr(scrape_websites, "async_safe_fetch", _fake_fetch)

    result = await scrape_websites.scrape_websites(["https://example.com"], mode="structured")

    assert result["urls"] == ["https://example.com"]
    assert "Test event listing" in result["structured_content"]


async def test_scrape_websites_skips_social_urls(monkeypatch) -> None:
    monkeypatch.setattr(scrape_websites, "async_safe_fetch", _fail_fetch)

    result = await scrape_websites.scrape_websites(["https://www.instagram.com/example/"])

    assert result["urls"] == []
    assert result["structured_content"] == ""


async def test_scrape_websites_unsupported_mode_defaults_to_structured(monkeypatch) -> None:
    calls: dict[str, bool] = {"structured": False}

    async def _fake_structured(urls: list[str]) -> ScrapeBatchResult:
        calls["structured"] = True
        return ScrapeBatchResult(
            summary="summary",
            structured_content="structured",
            urls=urls,
            used_llm=False,
        )

    monkeypatch.setattr(scrape_websites, "_scrape_structured_only", _fake_structured)

    result = await scrape_websites.scrape_websites(["https://example.com"], mode="hybrid")

    assert calls["structured"] is True
    assert result["summary"] == "summary"
    assert result["used_llm"] is False


async def test_scrape_websites_includes_urls_from_poster_text(monkeypatch) -> None:
    captured: dict[str, list[str]] = {}

    async def _fake_structured(urls: list[str]) -> ScrapeBatchResult:
        captured["urls"] = urls
        return ScrapeBatchResult(
            summary="summary",
            structured_content="structured",
            urls=urls,
            used_llm=False,
        )

    monkeypatch.setattr(scrape_websites, "_scrape_structured_only", _fake_structured)

    result = await scrape_websites.scrape_websites(
        [],
        poster_text="Extra context with https://example.com/event). and details",
        mode="structured",
    )

    assert captured["urls"] == ["https://example.com/event"]
    assert result["urls"] == ["https://example.com/event"]


async def test_scrape_websites_includes_uppercase_scheme_urls_from_poster_text(
    monkeypatch,
) -> None:
    captured: dict[str, list[str]] = {}

    async def _fake_structured(urls: list[str]) -> ScrapeBatchResult:
        captured["urls"] = urls
        return ScrapeBatchResult(
            summary="summary",
            structured_content="structured",
            urls=urls,
            used_llm=False,
        )

    monkeypatch.setattr(scrape_websites, "_scrape_structured_only", _fake_structured)

    result = await scrape_websites.scrape_websites(
        [],
        poster_text=(
            "Ticket links: HTTPS://example.com/event) and hTtP://example.org/show?ref=1."
        ),
        mode="structured",
    )

    assert captured["urls"] == [
        "HTTPS://example.com/event",
        "hTtP://example.org/show?ref=1",
    ]
    assert result["urls"] == [
        "HTTPS://example.com/event",
        "hTtP://example.org/show?ref=1",
    ]
