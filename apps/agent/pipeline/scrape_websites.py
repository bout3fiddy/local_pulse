from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from apps.agent.util.url_normalization import normalize_urls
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

INLINE_URL_RE = re.compile(r"https?://[^\s<>()\"']+", re.IGNORECASE)

SOCIAL_DOMAIN_SUFFIXES = {
    "facebook.com",
    "fb.com",
    "instagram.com",
    "linkedin.com",
    "pinterest.com",
    "snapchat.com",
    "threads.net",
    "tiktok.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "youtu.be",
}


def _is_social_url(url: str) -> bool:
    try:
        hostname = urlparse(url).hostname or ""
    except ValueError:
        return False
    hostname = hostname.lower()
    if not hostname:
        return False
    return any(
        hostname == suffix or hostname.endswith(f".{suffix}") for suffix in SOCIAL_DOMAIN_SUFFIXES
    )


def _filter_social_urls(urls: list[str]) -> tuple[list[str], list[str]]:
    allowed: list[str] = []
    blocked: list[str] = []
    for url in urls:
        if _is_social_url(url):
            blocked.append(url)
        else:
            allowed.append(url)
    return allowed, blocked


def _extract_minimal_text(html_content: bytes) -> str | None:
    soup = BeautifulSoup(html_content, "html.parser")
    text = soup.get_text(" ", strip=True)
    if not text:
        return None
    cleaned = " ".join(text.split())
    return cleaned or None


def _extract_urls_from_poster_text(poster_text: str | None) -> list[str]:
    if not poster_text:
        return []
    matches = INLINE_URL_RE.findall(poster_text)
    if not matches:
        return []
    cleaned = [match.rstrip(".,;:!?)\\]}") for match in matches]
    return normalize_urls(cleaned, validate=False)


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


async def scrape_websites(
    urls: list[str],
    *,
    poster_text: str | None = None,
    poster_id: str | None = None,
    run_id: str | None = None,
    stage: str | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    _ = poster_id, run_id, stage
    requested_mode = (mode or "").strip().lower() or "structured"
    normalized = normalize_urls(urls, validate=False)
    poster_text_urls = _extract_urls_from_poster_text(poster_text)
    if poster_text_urls:
        normalized = normalize_urls([*normalized, *poster_text_urls], validate=False)
    if not normalized:
        result = ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)
        return {
            "summary": result.summary,
            "structured_content": result.structured_content,
            "urls": result.urls,
            "used_llm": result.used_llm,
        }
    filtered, blocked = _filter_social_urls(normalized)
    if blocked:
        logger.info("Skipping social URLs for scraping: %s", ", ".join(blocked))
    if not filtered:
        result = ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)
        return {
            "summary": result.summary,
            "structured_content": result.structured_content,
            "urls": result.urls,
            "used_llm": result.used_llm,
        }

    if requested_mode != "structured":
        logger.info("Unsupported scrape mode '%s'; defaulting to structured.", requested_mode)
    result = await _scrape_structured_only(filtered)

    return {
        "summary": result.summary,
        "structured_content": result.structured_content,
        "urls": result.urls,
        "used_llm": result.used_llm,
    }


__all__ = ["scrape_websites"]
