from __future__ import annotations

import asyncio
import logging
from typing import Any

from apps.pipeline.enrichment.scrapers.website_scraper import (
    ScrapeBatchResult,
    scrape_and_synthesize_websites,
)
from apps.pipeline.enrichment.scrapers.website_scraper_extract import (
    _build_summary_from_structured,
    _extract_structured_page,
    _has_meaningful_extraction,
)
from apps.shared.settings import settings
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


async def _scrape_structured_only(urls: list[str]) -> ScrapeBatchResult:
    if not urls:
        return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

    semaphore = asyncio.Semaphore(5)

    async def _scrape(url: str) -> Any | None:
        async with semaphore:
            try:
                final_url, html_bytes = await async_safe_fetch(url)
                page = _extract_structured_page(final_url, html_bytes)
                if not _has_meaningful_extraction(page.extraction):
                    return None
                return page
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
) -> dict[str, Any]:
    normalized = _normalize_urls(urls)
    if not normalized:
        result = ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)
        return {
            "summary": result.summary,
            "structured_content": result.structured_content,
            "urls": result.urls,
            "used_llm": result.used_llm,
        }

    api_key = settings.openrouter_api_key or ""
    model = settings.scraper_model or settings.text_model or "google/gemini-3-flash-preview"

    try:
        result = await scrape_and_synthesize_websites(
            urls=normalized,
            api_key=api_key,
            model=model,
            max_tokens=settings.scraper_max_tokens,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            poster_text=poster_text,
        )
    except Exception as exc:
        logger.warning("Batch scrape failed; falling back to structured-only scrape: %s", exc)
        result = await _scrape_structured_only(normalized)

    return {
        "summary": result.summary,
        "structured_content": result.structured_content,
        "urls": result.urls,
        "used_llm": result.used_llm,
    }


__all__ = ["scrape_websites"]
