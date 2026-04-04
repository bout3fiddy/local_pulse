"""
Sophisticated Website Scraper - Website and Entity Scraping

Purpose:
    Advanced website scraping with URL shortener handling, dead link recovery,
    and LLM-based content synthesis for event context enrichment.

    Used by:
    - detection_organizer_agent_worker: Scrape poster-linked websites
    - enrichment providers: Scrape entity-specific websites

Critical Features:
    - URL shortener fallback (qr.link/e/Vogelfrei → vogelfrei.nl/com/org)
    - Domain hint extraction from poster text
    - Structured extraction (JSON-LD, ticketing URLs, date/price snippets)
    - Paragraph-focused HTML cleaning (script/style/nav/footer/header removal)
    - LLM consolidation (compact bullet list, de-duplicated facts)
    - BATCHED synthesis: Multiple URLs → single LLM call (cost optimization)
    - Structured excerpt limit per URL for LLM efficiency
    - Comprehensive error handling with graceful degradation

Navigation:
    - scrape_and_synthesize_websites(): Main entry point (batched)
    - _try_fallback_urls(): URL shortener recovery logic
    - _build_structured_excerpt(): Structured extraction + paragraphs
    - _extract_and_clean_html(): Paragraph extraction helper
    - _synthesize_batch_with_llm(): Batched LLM synthesis (multiple URLs → one call)

Design Decisions:
    - Async + concurrent fetches for integration with async workers
    - Handles URL shorteners intelligently using poster context
    - Defensive error handling (returns empty string on failure)
    - LLM consolidation cleans and de-duplicates extracted facts
    - BATCHED synthesis reduces LLM calls from N to 1 for N URLs

Dependencies:
    - requests: HTTP client
    - beautifulsoup4: HTML parsing
    - local_pulse.integrations.openrouter.client: LLM synthesis

Example Usage:
    from local_pulse.pipeline.enrichment.scrapers.website_scraper import scrape_and_synthesize_websites

    # Preferred: Batch multiple URLs into single LLM call
    result = await scrape_and_synthesize_websites(
        urls=["https://venue.nl/event/123", "https://artist.com"],
        api_key=os.getenv('OPENROUTER_API_KEY'),
        model="google/gemini-3-flash-preview"
    )
    summary = result.summary

Performance Notes:
    - HTTP request: 1-3 seconds per website (concurrent)
    - LLM synthesis: 1-2 seconds (one call for all URLs)
    - Total: 2-5 seconds regardless of URL count (vs N*2 for N URLs before)
    - Fallback attempts: 2-4 seconds additional if URL shortener
    - Memory: ~5-10MB per scrape
"""

import asyncio
import logging
from dataclasses import dataclass

import httpx

from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.pipeline.enrichment.constants import (
    WEBSITE_SCRAPER_CONCURRENCY_LIMIT,
    WEBSITE_SCRAPER_MAX_REDIRECTS,
    WEBSITE_SCRAPER_TIMEOUT_SECONDS,
)
from local_pulse.pipeline.enrichment.scrapers.website_scraper_extract import (
    StructuredExtraction,
    StructuredPageContent,
    _build_structured_excerpt,
    _build_summary_from_structured,
    _extract_and_clean_html,
    _extract_structured_page,
    _has_meaningful_extraction,
)
from local_pulse.pipeline.enrichment.scrapers.website_scraper_fallback import (
    _try_fallback_urls as _try_fallback_urls_with_fetch,
)
from local_pulse.pipeline.enrichment.scrapers.website_scraper_llm import _synthesize_batch_with_llm
from local_pulse.shared.url_validator import (
    URLValidationError,
    async_safe_fetch,
)

logger = logging.getLogger(__name__)

__all__ = [
    "ScrapeBatchResult",
    "StructuredExtraction",
    "StructuredPageContent",
    "_build_structured_excerpt",
    "_extract_and_clean_html",
    "_synthesize_batch_with_llm",
    "_try_fallback_urls",
    "scrape_and_synthesize_websites",
]


@dataclass(frozen=True)
class ScrapeBatchResult:
    """Structured scraping output for a batch of URLs."""

    summary: str
    structured_content: str
    urls: list[str]
    used_llm: bool


@dataclass(frozen=True)
class ScrapeFetchResult:
    """Fetched page payload with source metadata for extraction."""

    response: httpx.Response
    source_url: str
    used_fallback: bool


async def _try_fallback_urls(url: str, poster_text: str) -> httpx.Response | None:
    return await _try_fallback_urls_with_fetch(
        url,
        poster_text,
        fetcher=async_safe_fetch,
    )


async def _fetch_scrape_result(url: str, poster_text: str) -> ScrapeFetchResult | None:
    try:
        response = await async_safe_fetch(
            url,
            timeout=WEBSITE_SCRAPER_TIMEOUT_SECONDS,
            max_redirects=WEBSITE_SCRAPER_MAX_REDIRECTS,
        )
        response.raise_for_status()
        return ScrapeFetchResult(response=response, source_url=url, used_fallback=False)
    except URLValidationError as exc:
        logger.warning("   ⚠️  URL blocked by security policy: %s - %s", url, exc)
        return None
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        logger.warning("   ⚠️  Failed to fetch %s: %s", url, exc)
        fallback_response = await _try_fallback_urls(url, poster_text)
        if fallback_response is None:
            return None
        return ScrapeFetchResult(
            response=fallback_response,
            source_url=str(fallback_response.url),
            used_fallback=True,
        )


def _extract_meaningful_page(fetch_result: ScrapeFetchResult) -> StructuredPageContent | None:
    structured_page = _extract_structured_page(
        fetch_result.source_url,
        fetch_result.response.content,
    )
    if not _has_meaningful_extraction(structured_page.extraction):
        logger.warning("   ⚠️  No meaningful content extracted from %s", fetch_result.source_url)
        return None
    return structured_page


async def scrape_and_synthesize_websites(
    urls: list[str],
    api_key: str | None,
    model: str | None,
    max_tokens: int | None = None,
    poster_id: str | None = None,
    run_id: str | None = None,
    stage: str | None = None,
    poster_text: str | None = None,
    text_client: OpenRouterClient | None = None,
) -> ScrapeBatchResult:
    """
    Scrape multiple websites and synthesize ALL content in a SINGLE LLM call.

    This is the preferred entry point for batched URL processing.
    Reduces LLM calls from N to 1 for N URLs (significant cost savings).

    @param urls: List of website URLs to scrape (user URLs + website URL)
    @type urls: List[str]
    @param api_key: OpenRouter API key for LLM synthesis (required if text_client is None)
    @type api_key: str | None
    @param model: Model identifier for synthesis (required if text_client is None)
    @type model: str | None
    @param poster_id: Poster ID for cost tracking
    @type poster_id: str | None
    @param run_id: Run ID for cost tracking
    @type run_id: str | None
    @param stage: Pipeline stage for cost tracking
    @type stage: str | None
    @param poster_text: Poster text for URL shortener fallback (used to match domain hints)
    @type poster_text: str | None
    @param text_client: Optional LLM client override for synthesis
    @type text_client: OpenRouterClient | None
    @return: ScrapeBatchResult with summary and structured content
    @rtype: ScrapeBatchResult
    """
    if not urls:
        return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

    seen = set()
    unique_urls = []
    for url in urls:
        if url and url.strip():
            url_lower = url.strip().lower()
            if url_lower not in seen:
                seen.add(url_lower)
                unique_urls.append(url.strip())

    if not unique_urls:
        return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

    logger.info(f"🌐 Batch scraping {len(unique_urls)} website(s)")

    semaphore = asyncio.Semaphore(WEBSITE_SCRAPER_CONCURRENCY_LIMIT)
    scraped_pages: list[StructuredPageContent] = []

    async def _scrape_single(url: str) -> StructuredPageContent | None:
        async with semaphore:
            try:
                logger.info(f"   Scraping: {url}")
                fetch_result = await _fetch_scrape_result(url, poster_text or "")
                if fetch_result is None:
                    return None

                structured_page = _extract_meaningful_page(fetch_result)
                if structured_page is None:
                    return None

                if fetch_result.used_fallback:
                    logger.info("   ✅ Scraped %s chars via fallback", len(structured_page.excerpt))
                else:
                    logger.info(
                        "   ✅ Scraped %s chars from %s",
                        len(structured_page.excerpt),
                        url,
                    )
                return structured_page
            except Exception as e:
                logger.warning(f"   ⚠️  Error scraping {url}: {e}")
                return None

    results = await asyncio.gather(*[_scrape_single(url) for url in unique_urls])
    scraped_pages = [item for item in results if item]

    if not scraped_pages:
        logger.warning("❌ No content scraped from any URL")
        return ScrapeBatchResult(
            summary="",
            structured_content="",
            urls=unique_urls,
            used_llm=False,
        )

    structured_content_sections = [
        f"=== FROM: {page.url} ===\n{page.excerpt}" for page in scraped_pages
    ]
    structured_content = "\n\n".join(structured_content_sections)

    summary = _build_summary_from_structured(scraped_pages)
    used_llm = False

    if not summary:
        # Step 2: Synthesize ALL scraped content in ONE LLM call
        logger.info(
            "🔄 Synthesizing content from %s URL(s) in single LLM call",
            len(scraped_pages),
        )

        summary = await _synthesize_batch_with_llm(
            scraped_contents=structured_content_sections,
            api_key=api_key,
            model=model,
            max_tokens=max_tokens,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            text_client=text_client,
        )
        used_llm = True

        logger.info("✅ Batch synthesis complete: %s chars", len(summary))
    else:
        logger.info("✅ Structured extraction summary created without LLM")

    return ScrapeBatchResult(
        summary=summary.strip(),
        structured_content=structured_content.strip(),
        urls=unique_urls,
        used_llm=used_llm,
    )
