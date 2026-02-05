from __future__ import annotations

from types import SimpleNamespace

import httpx
import importlib
import pytest

fastapi = importlib.import_module("fastapi")
if not hasattr(fastapi, "Header"):
    pytest.skip("fastapi package missing Header in this environment", allow_module_level=True)

from apps.agent.pipeline import scrape_websites


def _stub_settings():
    return SimpleNamespace(exa_api_key=None)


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
    monkeypatch.setattr(scrape_websites, "get_agentic_settings", _stub_settings)
    monkeypatch.setattr(scrape_websites, "async_safe_fetch", _fake_fetch)

    result = await scrape_websites.scrape_websites(["https://example.com"])

    assert result["urls"] == ["https://example.com"]
    assert "Test event listing" in result["structured_content"]


async def test_scrape_websites_skips_social_urls(monkeypatch) -> None:
    monkeypatch.setattr(scrape_websites, "get_agentic_settings", _stub_settings)
    monkeypatch.setattr(scrape_websites, "async_safe_fetch", _fail_fetch)

    result = await scrape_websites.scrape_websites(["https://www.instagram.com/example/"])

    assert result["urls"] == []
    assert result["structured_content"] == ""


async def test_scrape_websites_exa_subpages_tiered(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    async def _fake_exa_get_contents(
        urls: list[str],
        *,
        settings,
        highlights_query: str | None,
        include_text: bool,
        run_id: str | None = None,
        stage: str | None = None,
        overrides=None,
    ):
        calls.append({"urls": urls, "overrides": overrides})
        results = [
            SimpleNamespace(url=url, id=None, highlights=[f"Content {idx}"], text=None, summary=None)
            for idx, url in enumerate(urls, start=1)
        ]
        return SimpleNamespace(results=results, statuses=[])

    monkeypatch.setattr(
        scrape_websites,
        "get_agentic_settings",
        lambda: SimpleNamespace(exa_api_key="key", exa_context_max_chars=10000),
    )
    monkeypatch.setattr(scrape_websites, "exa_get_contents", _fake_exa_get_contents)

    urls = [
        "https://example.com/one",
        "https://example.com/two",
        "https://example.com/three",
        "https://example.com/four",
    ]
    result = await scrape_websites.scrape_websites(urls)

    assert result["structured_content"]
    assert len(calls) == 2
    assert calls[0]["urls"] == urls[:3]
    assert calls[0]["overrides"] is None
    assert calls[1]["urls"] == urls[3:]
    assert calls[1]["overrides"] is not None
    assert calls[1]["overrides"].exa_contents_subpages == 0
