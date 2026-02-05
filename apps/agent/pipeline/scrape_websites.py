from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from apps.agent.pipeline.pi_text_client import PiTextClient
from apps.agent.search import SearchOverrides, exa_get_contents
from apps.agent.settings import get_agentic_settings
from apps.agent.util.url_normalization import normalize_urls
from apps.pipeline.enrichment.config import load_config
from apps.pipeline.enrichment.scrapers.website_scraper import (
    ScrapeBatchResult,
    scrape_and_synthesize_websites,
)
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

EXA_SUBPAGE_TIER1_URL_LIMIT = 3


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

    responses = []
    tier1_urls = urls[:EXA_SUBPAGE_TIER1_URL_LIMIT]
    tier2_urls = urls[EXA_SUBPAGE_TIER1_URL_LIMIT:]

    async def _fetch_exa_batch(
        batch_urls: list[str],
        *,
        overrides: SearchOverrides | None,
        label: str,
    ) -> None:
        if not batch_urls:
            return
        try:
            response = await exa_get_contents(
                batch_urls,
                settings=agentic_settings,
                highlights_query=highlights_query,
                include_text=False,
                overrides=overrides,
            )
            responses.append(response)
        except Exception as exc:
            logger.warning("Exa contents %s failed: %s", label, exc)

    await _fetch_exa_batch(tier1_urls, overrides=None, label="tier1")
    await _fetch_exa_batch(
        tier2_urls,
        overrides=SearchOverrides(exa_contents_subpages=0),
        label="tier2",
    )

    if not responses:
        return None

    sections: list[str] = []
    resolved_urls: list[str] = []
    used_llm = False
    for response in responses:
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


async def _scrape_with_llm(
    urls: list[str],
    *,
    poster_text: str | None,
    run_id: str | None,
    stage: str | None,
) -> ScrapeBatchResult | None:
    config = load_config()
    try:
        text_client = PiTextClient(settings=get_agentic_settings())
        return await scrape_and_synthesize_websites(
            urls=urls,
            api_key=None,
            model=config.scraper_model or config.text_model,
            max_tokens=config.scraper_max_tokens,
            poster_id=None,
            run_id=run_id,
            stage=stage,
            poster_text=poster_text,
            text_client=text_client,
        )
    except Exception as exc:
        logger.warning("LLM scrape failed: %s", exc)
        return None


async def scrape_websites(
    urls: list[str],
    *,
    poster_text: str | None = None,
    poster_id: str | None = None,
    run_id: str | None = None,
    stage: str | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    _ = poster_id
    requested_mode = (mode or "").strip().lower() or "exa"
    normalized = normalize_urls(urls, validate=False)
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

    result: ScrapeBatchResult | None = None
    if requested_mode == "llm":
        result = await _scrape_with_llm(
            filtered,
            poster_text=poster_text,
            run_id=run_id,
            stage=stage,
        )
        if not result:
            logger.info("LLM scrape unavailable; using structured-only scrape.")
            result = await _scrape_structured_only(filtered)
    elif requested_mode == "structured":
        result = await _scrape_structured_only(filtered)
    elif requested_mode == "hybrid":
        result = await _scrape_with_exa(filtered, poster_text=poster_text)
        if not result:
            result = await _scrape_with_llm(
                filtered,
                poster_text=poster_text,
                run_id=run_id,
                stage=stage,
            )
        if not result:
            logger.info("Hybrid scrape fallback; using structured-only scrape.")
            result = await _scrape_structured_only(filtered)
    else:
        result = await _scrape_with_exa(filtered, poster_text=poster_text)
        if not result:
            logger.info("Exa contents unavailable; using structured-only scrape.")
            result = await _scrape_structured_only(filtered)

    return {
        "summary": result.summary,
        "structured_content": result.structured_content,
        "urls": result.urls,
        "used_llm": result.used_llm,
    }


__all__ = ["scrape_websites"]
