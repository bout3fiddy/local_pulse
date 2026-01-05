"""
Sophisticated Website Scraper - QR URL and Entity Website Scraping

Purpose:
    Advanced website scraping with URL shortener handling, dead link recovery,
    and LLM-based content synthesis for event context enrichment.

    Used by:
    - detection_vision_worker: Scrape QR-detected websites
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
    - apps.enrichment.core.openrouter: LLM synthesis

Example Usage:
    from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_websites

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
import json
import logging
import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from apps.enrichment.config import SCRAPER_TEMPERATURE
from apps.shared.constants import (
    MIN_PATH_PART_LENGTH,
    WEBSITE_SCRAPER_CONCURRENCY_LIMIT,
    WEBSITE_SCRAPER_MAX_FACTS_FOR_SUMMARY,
    WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS,
    WEBSITE_SCRAPER_MAX_PARAGRAPH_COUNT,
    WEBSITE_SCRAPER_MAX_REDIRECTS,
    WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION,
    WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS,
    WEBSITE_SCRAPER_MIN_FACTS_FOR_SUMMARY,
    WEBSITE_SCRAPER_MIN_PARAGRAPH_LENGTH,
    WEBSITE_SCRAPER_TIMEOUT_SECONDS,
)
from apps.shared.url_validator import (
    URLValidationError,
    async_safe_fetch,
    extract_url_path_segments,
)

logger = logging.getLogger(__name__)

# HTTP request configuration constants are centralized in apps.shared.constants

TICKET_KEYWORDS = (
    "ticket",
    "tickets",
    "kaart",
    "kaarten",
    "karten",
    "billet",
    "billets",
    "tix",
    "buy",
    "reserve",
)

PRICE_PATTERN = re.compile(r"(€|\$|£|\bEUR\b|\bUSD\b|\bGBP\b)", re.IGNORECASE)
DATE_PATTERN = re.compile(
    r"\b(\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?|"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*|"
    r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class StructuredExtraction:
    """Structured fields extracted from an event page."""

    title: str
    meta_description: str
    json_ld_events: list[dict[str, str]]
    time_tags: list[str]
    date_snippets: list[str]
    price_snippets: list[str]
    ticket_urls: list[str]
    paragraphs: list[str]


@dataclass(frozen=True)
class StructuredPageContent:
    """Structured extraction plus formatted excerpt for a single URL."""

    url: str
    excerpt: str
    extraction: StructuredExtraction


@dataclass(frozen=True)
class ScrapeBatchResult:
    """Structured scraping output for a batch of URLs."""

    summary: str
    structured_content: str
    urls: list[str]
    used_llm: bool


async def _try_fallback_urls(url: str, poster_text: str) -> httpx.Response | None:
    """
    Try fallback URLs when original fails (URL shorteners, dead links).

    Extracts domain hints from URL path and poster text, then tries
    common TLDs (.nl, .com, .org).

    Example: qr.link/e/Vogelfrei + poster has "VOGELFREI" → try vogelfrei.nl

    @param url: Original URL that failed
    @type url: str
    @param poster_text: Poster text for domain hints
    @type poster_text: str
    @return: Response object or None if all attempts fail
    """

    path_parts = extract_url_path_segments(url)

    domain_hint = None
    for part in path_parts:
        if len(part) > MIN_PATH_PART_LENGTH and part.lower() in poster_text.lower():
            domain_hint = part.lower()
            break

    if not domain_hint:
        logger.debug("No domain hint found in URL path for fallback")
        return None

    for tld in [".com", ".org", ".net", ".io", ".co"]:
        fallback_url = f"https://www.{domain_hint}{tld}"
        logger.info(f"🔄 Trying fallback URL: {fallback_url}")

        try:
            response = await async_safe_fetch(
                fallback_url,
                timeout=WEBSITE_SCRAPER_TIMEOUT_SECONDS,
                max_redirects=WEBSITE_SCRAPER_MAX_REDIRECTS,
            )
            response.raise_for_status()
            logger.info(f"✅ Fallback successful: {response.url}")
            return response
        except URLValidationError as e:
            logger.debug(f"Fallback URL blocked by security policy: {fallback_url} - {e}")
            continue
        except Exception as e:
            # Expected: connection failures when trying fallback TLDs that don't exist
            logger.debug(
                f"Fallback URL failed (expected for non-existent domains): {fallback_url} - {e}"
            )
            continue

    return None


def _extract_json_ld_events(soup: BeautifulSoup) -> list[dict[str, str]]:
    """Extract simplified Event objects from JSON-LD scripts."""
    events: list[dict[str, str]] = []

    scripts = soup.find_all("script", type="application/ld+json")
    for script in scripts:
        raw = script.string or script.get_text(strip=True)
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue

        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
                continue
            if not isinstance(item, dict):
                continue

            if "@graph" in item and isinstance(item["@graph"], list):
                stack.extend(item["@graph"])
                continue

            event_type = item.get("@type")
            if isinstance(event_type, list):
                is_event = any(str(t).lower() == "event" for t in event_type)
            else:
                is_event = str(event_type).lower() == "event"

            if not is_event:
                continue

            simplified: dict[str, str] = {}
            for key in ("name", "startDate", "endDate", "url"):
                value = item.get(key)
                if value:
                    simplified[key] = str(value)

            location = item.get("location")
            if isinstance(location, dict):
                loc_name = location.get("name")
                loc_address = (
                    location.get("address", {}).get("streetAddress")
                    if isinstance(location.get("address"), dict)
                    else location.get("address")
                )
                if loc_name or loc_address:
                    simplified["location"] = ", ".join(
                        part for part in (loc_name, loc_address) if part
                    )

            offers = item.get("offers")
            if isinstance(offers, dict):
                price = offers.get("price")
                currency = offers.get("priceCurrency")
                offer_url = offers.get("url")
                parts = [str(price) if price else "", str(currency) if currency else ""]
                offer_text = " ".join(part for part in parts if part)
                if offer_text:
                    simplified["price"] = offer_text
                if offer_url:
                    simplified["ticket_url"] = str(offer_url)

            if simplified:
                events.append(simplified)

    return events[:WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION]


def _extract_meta(soup: BeautifulSoup, *names: str) -> str:
    """Extract meta content by name or property."""
    for name in names:
        tag = soup.find("meta", attrs={"name": name}) or soup.find("meta", attrs={"property": name})
        if tag and tag.get("content"):
            return str(tag.get("content")).strip()
    return ""


def _extract_paragraphs(soup: BeautifulSoup) -> list[str]:
    """Extract cleaned paragraph text."""
    paragraphs = []
    for p in soup.find_all("p"):
        text = p.get_text(" ", strip=True)
        if not text:
            continue
        if len(text) < WEBSITE_SCRAPER_MIN_PARAGRAPH_LENGTH:
            continue
        paragraphs.append(text[:WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS])
        if len(paragraphs) >= WEBSITE_SCRAPER_MAX_PARAGRAPH_COUNT:
            break
    return paragraphs


def _extract_ticket_urls(soup: BeautifulSoup) -> list[str]:
    """Extract ticketing URLs by keyword heuristics."""
    urls: list[str] = []
    for link in soup.find_all("a", href=True):
        href = str(link.get("href")).strip()
        text = link.get_text(" ", strip=True).lower()
        haystack = f"{href.lower()} {text}"
        if any(keyword in haystack for keyword in TICKET_KEYWORDS) and href not in urls:
            urls.append(href)
        if len(urls) >= WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION:
            break
    return urls


def _extract_snippets(paragraphs: list[str], pattern: re.Pattern[str]) -> list[str]:
    """Extract short snippets matching a regex pattern."""
    snippets = []
    for text in paragraphs:
        if pattern.search(text):
            snippets.append(text[:WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS])
        if len(snippets) >= WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION:
            break
    return snippets


def _extract_time_tags(soup: BeautifulSoup) -> list[str]:
    """Extract text from <time> tags."""
    results = []
    for tag in soup.find_all("time"):
        text = tag.get_text(" ", strip=True)
        if text:
            results.append(text)
        if len(results) >= WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION:
            break
    return results


def _extract_structured_data(html_content: bytes) -> StructuredExtraction:
    """Extract structured fields for summary generation and LLM consolidation."""
    soup = BeautifulSoup(html_content, "html.parser")
    json_ld_events = _extract_json_ld_events(soup)

    for element in soup(
        ["script", "style", "nav", "footer", "header", "noscript", "aside", "form"]
    ):
        element.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    og_title = _extract_meta(soup, "og:title", "twitter:title")
    meta_description = _extract_meta(soup, "description", "og:description", "twitter:description")

    paragraphs = _extract_paragraphs(soup)
    ticket_urls = _extract_ticket_urls(soup)
    time_tags = _extract_time_tags(soup)
    date_snippets = _extract_snippets(paragraphs, DATE_PATTERN)
    price_snippets = _extract_snippets(paragraphs, PRICE_PATTERN)
    return StructuredExtraction(
        title=og_title or title,
        meta_description=meta_description,
        json_ld_events=json_ld_events,
        time_tags=time_tags,
        date_snippets=date_snippets,
        price_snippets=price_snippets,
        ticket_urls=ticket_urls,
        paragraphs=paragraphs,
    )


def _format_structured_excerpt(url: str, extraction: StructuredExtraction) -> str:
    """Render structured extraction into a compact excerpt for LLM input."""
    lines = [f"SOURCE: {url}"]

    if extraction.title:
        lines.append(f"Title: {extraction.title}")
    if extraction.meta_description:
        lines.append(f"Meta: {extraction.meta_description}")
    if extraction.json_ld_events:
        lines.append("JSON-LD Events:")
        for event in extraction.json_ld_events:
            lines.append(f"- {json.dumps(event, ensure_ascii=True)}")
    if extraction.time_tags:
        lines.append("Time Tags:")
        for text in extraction.time_tags:
            lines.append(f"- {text}")
    if extraction.date_snippets:
        lines.append("Date Snippets:")
        for text in extraction.date_snippets:
            lines.append(f"- {text}")
    if extraction.price_snippets:
        lines.append("Price Snippets:")
        for text in extraction.price_snippets:
            lines.append(f"- {text}")
    if extraction.ticket_urls:
        lines.append("Ticket URLs:")
        for ticket in extraction.ticket_urls:
            lines.append(f"- {ticket}")
    if extraction.paragraphs:
        lines.append("Paragraphs:")
        for paragraph in extraction.paragraphs:
            lines.append(f"- {paragraph}")

    excerpt = "\n".join(lines).strip()
    return excerpt[:WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS]


def _build_structured_excerpt(url: str, html_content: bytes) -> str:
    """Build a structured excerpt focused on paragraphs and key factual hints."""
    extraction = _extract_structured_data(html_content)
    return _format_structured_excerpt(url, extraction)


def _extract_structured_page(url: str, html_content: bytes) -> StructuredPageContent:
    """Extract both structured data and formatted excerpt for a page."""
    extraction = _extract_structured_data(html_content)
    excerpt = _format_structured_excerpt(url, extraction)
    return StructuredPageContent(url=url, excerpt=excerpt, extraction=extraction)


def _extract_and_clean_html(html_content: bytes) -> str:
    """
    Parse HTML and extract clean text content.

    Focuses on paragraph content, stripping navigation and scripts.
    Limits to concise excerpts for efficient LLM processing.

    @param html_content: Raw HTML bytes
    @type html_content: bytes
    @return: Cleaned text content
    @rtype: str
    """
    # Parse HTML
    soup = BeautifulSoup(html_content, "html.parser")

    # Remove script, style, nav, footer, header elements
    for element in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
        element.decompose()

    paragraphs = _extract_paragraphs(soup)

    page_text = "\n".join(paragraphs).strip()
    page_text = " ".join(page_text.split())
    return page_text[:WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS]


def _build_summary_from_structured(pages: list[StructuredPageContent]) -> str:
    """Build a bullet summary from structured fields when possible."""
    facts: list[str] = []
    seen: set[str] = set()

    def _add_fact(fact: str) -> None:
        normalized = fact.strip()
        if not normalized or normalized.lower() in seen:
            return
        seen.add(normalized.lower())
        facts.append(normalized)

    for page in pages:
        extraction = page.extraction

        for event in extraction.json_ld_events:
            name = event.get("name")
            if name:
                _add_fact(f"Event: {name}")
            start_date = event.get("startDate")
            if start_date:
                _add_fact(f"Start: {start_date}")
            end_date = event.get("endDate")
            if end_date:
                _add_fact(f"End: {end_date}")
            location = event.get("location")
            if location:
                _add_fact(f"Location: {location}")
            price = event.get("price")
            if price:
                _add_fact(f"Price: {price}")
            ticket_url = event.get("ticket_url")
            if ticket_url:
                _add_fact(f"Ticketing: {ticket_url}")

        for ticket_url in extraction.ticket_urls:
            _add_fact(f"Ticketing: {ticket_url}")

        for snippet in extraction.date_snippets:
            _add_fact(f"Date/Time: {snippet}")

        for snippet in extraction.price_snippets:
            _add_fact(f"Price: {snippet}")

        for snippet in extraction.time_tags:
            _add_fact(f"Time: {snippet}")

        if extraction.meta_description:
            _add_fact(f"Summary: {extraction.meta_description}")

    if len(facts) < WEBSITE_SCRAPER_MIN_FACTS_FOR_SUMMARY:
        return ""

    trimmed_facts = facts[:WEBSITE_SCRAPER_MAX_FACTS_FOR_SUMMARY]
    return "\n".join(f"- {fact}" for fact in trimmed_facts)


def _has_meaningful_extraction(extraction: StructuredExtraction) -> bool:
    """Return True if structured extraction has meaningful content."""
    return bool(
        extraction.title
        or extraction.meta_description
        or extraction.json_ld_events
        or extraction.time_tags
        or extraction.date_snippets
        or extraction.price_snippets
        or extraction.ticket_urls
        or extraction.paragraphs
    )


async def scrape_and_synthesize_websites(
    urls: list[str],
    api_key: str,
    model: str,
    max_tokens: int | None = None,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
    poster_text: str = None,
) -> ScrapeBatchResult:
    """
    Scrape multiple websites and synthesize ALL content in a SINGLE LLM call.

    This is the preferred entry point for batched URL processing.
    Reduces LLM calls from N to 1 for N URLs (significant cost savings).

    @param urls: List of website URLs to scrape (user URLs + QR URL)
    @type urls: List[str]
    @param api_key: OpenRouter API key for LLM synthesis
    @type api_key: str
    @param model: Model identifier for synthesis
    @type model: str
    @param poster_id: Poster ID for cost tracking
    @type poster_id: str
    @param run_id: Run ID for cost tracking
    @type run_id: str
    @param stage: Pipeline stage for cost tracking
    @type stage: str
    @param poster_text: Poster text for URL shortener fallback (used to match domain hints)
    @type poster_text: str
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

                try:
                    response = await async_safe_fetch(
                        url,
                        timeout=WEBSITE_SCRAPER_TIMEOUT_SECONDS,
                        max_redirects=WEBSITE_SCRAPER_MAX_REDIRECTS,
                    )
                    response.raise_for_status()
                    structured_page = _extract_structured_page(url, response.content)

                    if not _has_meaningful_extraction(structured_page.extraction):
                        logger.warning("   ⚠️  No meaningful content extracted from %s", url)
                        return None

                    logger.info(
                        "   ✅ Scraped %s chars from %s",
                        len(structured_page.excerpt),
                        url,
                    )
                    return structured_page

                except URLValidationError as e:
                    logger.warning(f"   ⚠️  URL blocked by security policy: {url} - {e}")
                    return None

                except (httpx.ConnectError, httpx.TimeoutException) as e:
                    logger.warning(f"   ⚠️  Failed to fetch {url}: {e}")
                    response = await _try_fallback_urls(url, poster_text or "")
                    if response:
                        structured_page = _extract_structured_page(
                            str(response.url),
                            response.content,
                        )
                        if _has_meaningful_extraction(structured_page.extraction):
                            logger.info(
                                "   ✅ Scraped %s chars via fallback",
                                len(structured_page.excerpt),
                            )
                            return structured_page
                    return None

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


async def _synthesize_batch_with_llm(
    scraped_contents: list[str],
    api_key: str,
    model: str,
    max_tokens: int | None = None,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
) -> str:
    """
    Synthesize multiple scraped website contents in a SINGLE LLM call.

    @param scraped_contents: List of formatted content blocks
    @type scraped_contents: List[str]
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Model identifier
    @type model: str
    @return: Synthesized event context
    @rtype: str
    """
    from apps.enrichment.core.openrouter import OpenRouterClient

    openrouter = OpenRouterClient(api_key=api_key, model=model)

    combined_content = "\n\n".join(scraped_contents)

    synthesis_prompt = f"""You are consolidating scraped event information into a compact, factual summary.

WEBSITE CONTENTS:
{combined_content}

YOUR TASK:
- De-duplicate and clean the extracted facts
- Keep only concrete, verifiable details (date, time, venue, ticketing, price, participants)
- Do NOT add marketing language or speculation

OUTPUT FORMAT:
- 6-10 short bullet points max
- Each bullet should be a single factual statement
- Include URLs as-is when present

Return ONLY the bullet list, no JSON, no explanations."""

    synthesized = await openrouter.generate_text_async(
        synthesis_prompt,
        max_tokens=max_tokens,
        temperature=SCRAPER_TEMPERATURE,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage,
    )

    return synthesized.strip()
