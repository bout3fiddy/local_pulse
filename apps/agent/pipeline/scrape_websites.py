from __future__ import annotations

import asyncio
import logging
from typing import Any

from bs4 import BeautifulSoup

from apps.agent.search import exa_get_contents
from apps.agent.settings import get_agentic_settings
from apps.pipeline.enrichment.scrapers.website_scraper import ScrapeBatchResult
from apps.pipeline.enrichment.scrapers.website_scraper_extract import (
    StructuredExtraction,
    StructuredPageContent,
    _build_summary_from_structured,
    _extract_structured_page,
    _format_structured_excerpt,
    _has_meaningful_extraction,
)
from apps.shared.constants import WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS
from apps.shared.url_validator import URLValidationError, async_safe_fetch

logger = logging.getLogger(__name__)


def _normalize_urls(urls: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        if not url:
            continue
        stripped = url.strip()
        if not stripped:
            continue
        key = stripped.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(stripped)
    return unique


def _extract_minimal_text(html_content: bytes) -> str | None:
    soup = BeautifulSoup(html_content, "html.parser")
    text = soup.get_text(" ", strip=True)
    if not text:
        return None
    cleaned = " ".join(text.split())
    return cleaned or None


async def _scrape_structured_only(urls: list[str]) -> ScrapeBatchResult:
    if not urls:
        return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

    semaphore = asyncio.Semaphore(5)

    async def _scrape(url: str) -> Any | None:
        async with semaphore:
            try:
                response = await async_safe_fetch(url)
                final_url = str(response.url)
                page = _extract_structured_page(final_url, response.content)
                if _has_meaningful_extraction(page.extraction):
                    return page

                fallback_text = _extract_minimal_text(response.content)
                if not fallback_text:
                    return None
                trimmed = fallback_text[:WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS]
                extraction = StructuredExtraction(
                    title="",
                    meta_description="",
                    json_ld_events=[],
                    time_tags=[],
                    date_snippets=[],
                    price_snippets=[],
                    ticket_urls=[],
                    paragraphs=[trimmed],
                )
                excerpt = _format_structured_excerpt(final_url, extraction)
                return StructuredPageContent(
                    url=final_url,
                    excerpt=excerpt,
                    extraction=extraction,
                )
            except URLValidationError as exc:
                logger.warning("URL blocked by security policy: %s (%s)", url, exc)
                return None
            except Exception as exc:
                logger.warning("Failed to scrape %s: %s", url, exc)
                return None

    results = await asyncio.gather(*[_scrape(url) for url in urls])
    pages = [p for p in results if p]
    if not pages:
        return ScrapeBatchResult(summary="", structured_content="", urls=urls, used_llm=False)

    structured_sections = [f"=== FROM: {page.url} ===\n{page.excerpt}" for page in pages]
    structured_content = "\n\n".join(structured_sections)
    summary = _build_summary_from_structured(pages)

    return ScrapeBatchResult(
        summary=summary or structured_content,
        structured_content=structured_content,
        urls=[page.url for page in pages],
        used_llm=False,
    )


def _truncate_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


async def _scrape_with_exa(
    urls: list[str],
    *,
    poster_text: str | None,
) -> ScrapeBatchResult | None:
    agentic_settings = get_agentic_settings()
    if not agentic_settings.exa_api_key:
        return None

    highlights_query = None
    if poster_text:
        highlights_query = _truncate_text(poster_text.strip(), 160)

    try:
        response = await exa_get_contents(
            urls,
            settings=agentic_settings,
            highlights_query=highlights_query,
            include_text=False,
        )
    except Exception as exc:
        logger.warning("Exa contents fallback failed: %s", exc)
        return None

    sections: list[str] = []
    resolved_urls: list[str] = []
    used_llm = False
    for result in response.results:
        content = ""
        if result.highlights:
            content = "\n".join(result.highlights)
        elif result.text:
            content = result.text
        elif result.summary:
            content = result.summary
            used_llm = True
        if not content:
            continue
        source = result.url or result.id or "unknown"
        resolved_urls.append(source)
        sections.append(f"=== FROM: {source} ===\n{content}")

    for status in response.statuses:
        if status.status == "error":
            logger.warning("Exa contents error: %s (%s)", status.url or status.id, status.error)

    if not sections:
        return None

    structured_content = "\n\n".join(sections)
    structured_content = _truncate_text(structured_content, agentic_settings.exa_context_max_chars)

    return ScrapeBatchResult(
        summary=structured_content,
        structured_content=structured_content,
        urls=resolved_urls or urls,
        used_llm=used_llm,
    )


async def scrape_websites(
    urls: list[str],
    *,
    poster_text: str | None = None,
    poster_id: str | None = None,
    run_id: str | None = None,
    stage: str | None = None,
) -> dict[str, Any]:
    _ = poster_id
    _ = run_id
    _ = stage
    normalized = _normalize_urls(urls)
    if not normalized:
        result = ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)
        return {
            "summary": result.summary,
            "structured_content": result.structured_content,
            "urls": result.urls,
            "used_llm": result.used_llm,
        }

    result = await _scrape_with_exa(normalized, poster_text=poster_text)
    if not result:
        logger.info("Exa contents unavailable; using structured-only scrape.")
        result = await _scrape_structured_only(normalized)

    return {
        "summary": result.summary,
        "structured_content": result.structured_content,
        "urls": result.urls,
        "used_llm": result.used_llm,
    }


__all__ = ["scrape_websites"]
