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
