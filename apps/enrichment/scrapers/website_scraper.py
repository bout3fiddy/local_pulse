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
    - BeautifulSoup HTML cleaning (script/style/nav/footer/header removal)
    - LLM synthesis (2-3 paragraph event summary)
    - BATCHED synthesis: Multiple URLs → single LLM call (cost optimization)
    - 3000 char scrape limit per URL for LLM efficiency
    - Comprehensive error handling with graceful degradation

Navigation:
    - scrape_and_synthesize_websites(): Main entry point (batched, preferred)
    - scrape_and_synthesize_website(): Legacy single-URL entry point
    - _try_fallback_urls(): URL shortener recovery logic
    - _extract_and_clean_html(): HTML parsing and cleaning
    - _synthesize_batch_with_llm(): Batched LLM synthesis (multiple URLs → one call)

Design Decisions:
    - Async function for integration with async workers
    - Handles URL shorteners intelligently using poster context
    - Defensive error handling (returns empty string on failure)
    - LLM synthesis creates value-added event context (not raw HTML)
    - BATCHED synthesis reduces LLM calls from N to 1 for N URLs

Dependencies:
    - requests: HTTP client
    - beautifulsoup4: HTML parsing
    - apps.enrichment.core.openrouter: LLM synthesis

Example Usage:
    from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_websites

    # Preferred: Batch multiple URLs into single LLM call
    content = await scrape_and_synthesize_websites(
        urls=["https://venue.nl/event/123", "https://artist.com"],
        api_key=os.getenv('OPENROUTER_API_KEY'),
        model="google/gemini-3-flash-preview"
    )

Performance Notes:
    - HTTP request: 1-3 seconds per website (sequential)
    - LLM synthesis: 1-2 seconds (one call for all URLs)
    - Total: 2-5 seconds regardless of URL count (vs N*2 for N URLs before)
    - Fallback attempts: 2-4 seconds additional if URL shortener
    - Memory: ~5-10MB per scrape
"""

import logging
from typing import Any
from urllib.parse import urlparse

from apps.shared.constants import MIN_PATH_PART_LENGTH
from apps.shared.url_validator import URLValidationError, safe_fetch

logger = logging.getLogger(__name__)


async def scrape_and_synthesize_website(
    url: str,
    poster_text: str,
    vision_context: dict[str, Any],
    api_key: str,
    model: str,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
) -> str:
    """
    Scrape website and synthesize content into event context.

    Handles URL shorteners and dead links intelligently by inferring
    actual domains from poster text and URL patterns.

    @param url: Website URL to scrape
    @type url: str
    @param poster_text: Poster text for context (used for domain hints)
    @type poster_text: str
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param api_key: OpenRouter API key for LLM synthesis
    @type api_key: str
    @param model: Vision model for synthesis
    @type model: str
    @return: Synthesized event context (2-3 paragraphs) or empty string on failure
    @rtype: str
    """
    try:
        import requests

        logger.info(f"🌐 Scraping website: {url}")

        # Try scraping the URL with SSRF protection
        try:
            # Use safe_fetch for SSRF protection (validates URL, blocks private IPs, handles redirects safely)
            response = safe_fetch(url, timeout=10, max_redirects=3)
            response.raise_for_status()
            logger.info(f"✅ Website loaded (final URL: {response.url})")

        except URLValidationError as e:
            # URL blocked by SSRF protection
            logger.warning(f"⚠️  URL blocked by security policy: {url} - {e}")
            return ""

        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            # URL shortener or dead link - try to infer actual domain
            logger.warning(f"⚠️  Original URL failed: {e}")

            # Try fallback URLs based on domain hints
            response = _try_fallback_urls(url, poster_text)

            if response is None:
                logger.error(f"❌ All fallback attempts failed for {url}")
                return ""

        # Extract and clean HTML
        page_text = _extract_and_clean_html(response.content)

        if not page_text:
            logger.warning(f"⚠️  No text content extracted from {url}")
            return ""

        logger.info(f"📄 Scraped {len(page_text)} characters from website")

        # Synthesize with LLM
        synthesized = await _synthesize_with_llm(
            page_text=page_text,
            poster_text=poster_text,
            vision_context=vision_context,
            api_key=api_key,
            model=model,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

        logger.info(f"✅ Synthesized {len(synthesized)} characters from website content")

        return synthesized.strip()

    except requests.exceptions.RequestException as e:
        logger.warning(f"Failed to scrape website {url}: {e}")
        return ""
    except Exception as e:
        logger.error(f"Website scraping/synthesis failed: {e}")
        return ""


def _try_fallback_urls(url: str, poster_text: str):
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

    parsed = urlparse(url)
    path_parts = parsed.path.strip("/").split("/")

    # Look for domain hints in path (e.g., qr.link/e/Vogelfrei → vogelfrei)
    domain_hint = None
    for part in path_parts:
        if len(part) > MIN_PATH_PART_LENGTH and part.lower() in poster_text.lower():
            domain_hint = part.lower()
            break

    if not domain_hint:
        logger.debug("No domain hint found in URL path for fallback")
        return None

    # Try common TLDs (global TLDs first, then country-specific)
    for tld in [".com", ".org", ".net", ".io", ".co"]:
        fallback_url = f"https://www.{domain_hint}{tld}"
        logger.info(f"🔄 Trying fallback URL: {fallback_url}")

        try:
            # Use safe_fetch for SSRF protection
            response = safe_fetch(fallback_url, timeout=10, max_redirects=3)
            response.raise_for_status()
            logger.info(f"✅ Fallback successful: {response.url}")
            return response
        except URLValidationError as e:
            logger.debug(f"Fallback URL blocked by security policy: {fallback_url} - {e}")
            continue
        except Exception:
            continue

    return None


def _extract_and_clean_html(html_content: bytes) -> str:
    """
    Parse HTML and extract clean text content.

    Removes navigation, scripts, styles, and other non-content elements.
    Limits to 3000 chars for efficient LLM processing.

    @param html_content: Raw HTML bytes
    @type html_content: bytes
    @return: Cleaned text content
    @rtype: str
    """
    from bs4 import BeautifulSoup

    # Parse HTML
    soup = BeautifulSoup(html_content, "html.parser")

    # Remove script, style, nav, footer, header elements
    for element in soup(["script", "style", "nav", "footer", "header"]):
        element.decompose()

    # Extract text content
    page_text = soup.get_text(separator=" ", strip=True)

    # Clean up whitespace
    page_text = " ".join(page_text.split())

    # Limit to first 3000 chars for LLM processing
    page_text = page_text[:3000]

    return page_text


async def _synthesize_with_llm(
    page_text: str,
    poster_text: str,
    vision_context: dict[str, Any],
    api_key: str,
    model: str,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
) -> str:
    """
    Synthesize scraped website content using LLM.

    Creates context-aware 2-3 paragraph summary that enriches event understanding.

    @param page_text: Cleaned website text
    @type page_text: str
    @param poster_text: Poster text for context
    @type poster_text: str
    @param vision_context: Vision analysis context
    @type vision_context: Dict[str, Any]
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Model identifier
    @type model: str
    @return: Synthesized event context
    @rtype: str
    """
    from apps.enrichment.core.openrouter import OpenRouterClient

    openrouter = OpenRouterClient(api_key=api_key, model=model)

    synthesis_prompt = f"""You are synthesizing website content into event context.

POSTER CONTEXT:
{poster_text}

POSTER THEME: {vision_context.get("overall_theme", "Unknown")}

WEBSITE CONTENT:
{page_text}

YOUR TASK:
Extract and synthesize event-relevant information from the website that adds value beyond what's on the poster.

Focus on:
- Event background and purpose
- Organizer information and mission
- Additional context about performers/participants
- Important details not visible on poster
- Practical information for attendees

Create a concise 2-3 paragraph summary that enriches understanding of this event.
Write in clear, informative prose suitable for event descriptions.

Return ONLY the synthesized text, no JSON, no explanations."""

    synthesized = openrouter.generate_text(
        synthesis_prompt,
        temperature=0.3,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage,
    )

    return synthesized.strip()


async def scrape_and_synthesize_websites(
    urls: list[str],
    api_key: str,
    model: str,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
) -> str:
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
    @return: Synthesized event context from all URLs combined
    @rtype: str
    """
    import requests

    if not urls:
        return ""

    # Deduplicate URLs (case-insensitive)
    seen = set()
    unique_urls = []
    for url in urls:
        if url and url.strip():
            url_lower = url.strip().lower()
            if url_lower not in seen:
                seen.add(url_lower)
                unique_urls.append(url.strip())

    if not unique_urls:
        return ""

    logger.info(f"🌐 Batch scraping {len(unique_urls)} website(s)")

    # Step 1: Scrape all URLs (HTTP requests)
    scraped_contents: list[tuple[str, str]] = []  # List of (url, content) tuples

    for url in unique_urls:
        try:
            logger.info(f"   Scraping: {url}")

            # Try scraping with SSRF protection
            try:
                response = safe_fetch(url, timeout=10, max_redirects=3)
                response.raise_for_status()
                page_text = _extract_and_clean_html(response.content)

                if page_text:
                    scraped_contents.append((url, page_text))
                    logger.info(f"   ✅ Scraped {len(page_text)} chars from {url}")
                else:
                    logger.warning(f"   ⚠️  No content extracted from {url}")

            except URLValidationError as e:
                logger.warning(f"   ⚠️  URL blocked by security policy: {url} - {e}")
                continue

            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                logger.warning(f"   ⚠️  Failed to fetch {url}: {e}")
                # Try fallback for potential URL shorteners
                response = _try_fallback_urls(url, "")
                if response:
                    page_text = _extract_and_clean_html(response.content)
                    if page_text:
                        scraped_contents.append((url, page_text))
                        logger.info(f"   ✅ Scraped {len(page_text)} chars via fallback")
                continue

        except Exception as e:
            logger.warning(f"   ⚠️  Error scraping {url}: {e}")
            continue

    if not scraped_contents:
        logger.warning("❌ No content scraped from any URL")
        return ""

    # Step 2: Synthesize ALL scraped content in ONE LLM call
    logger.info(f"🔄 Synthesizing content from {len(scraped_contents)} URL(s) in single LLM call")

    synthesized = await _synthesize_batch_with_llm(
        scraped_contents=scraped_contents,
        api_key=api_key,
        model=model,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage,
    )

    logger.info(f"✅ Batch synthesis complete: {len(synthesized)} chars")
    return synthesized


async def _synthesize_batch_with_llm(
    scraped_contents: list[tuple[str, str]],
    api_key: str,
    model: str,
    poster_id: str = None,
    run_id: str = None,
    stage: str = None,
) -> str:
    """
    Synthesize multiple scraped website contents in a SINGLE LLM call.

    @param scraped_contents: List of (url, content) tuples
    @type scraped_contents: List[Tuple[str, str]]
    @param api_key: OpenRouter API key
    @type api_key: str
    @param model: Model identifier
    @type model: str
    @return: Synthesized event context
    @rtype: str
    """
    from apps.enrichment.core.openrouter import OpenRouterClient

    openrouter = OpenRouterClient(api_key=api_key, model=model)

    # Build combined content section
    content_sections = []
    for url, content in scraped_contents:
        content_sections.append(f"=== FROM: {url} ===\n{content}")

    combined_content = "\n\n".join(content_sections)

    synthesis_prompt = f"""You are synthesizing website content from multiple sources into unified event context.

WEBSITE CONTENTS:
{combined_content}

YOUR TASK:
Extract and synthesize event-relevant information from ALL websites into a cohesive summary.
Combine information from different sources, avoiding repetition.

Focus on:
- Event background and purpose
- Organizer information and mission
- Key performers, participants, or featured content
- Important practical details (what to expect, special features)
- Unique aspects that make this event worth attending

Create a concise 2-4 paragraph summary that provides comprehensive event context.
Write in clear, informative prose suitable for event descriptions.
Do NOT list sources separately - synthesize into unified narrative.

Return ONLY the synthesized text, no JSON, no explanations."""

    synthesized = openrouter.generate_text(
        synthesis_prompt,
        temperature=0.3,
        poster_id=poster_id,
        run_id=run_id,
        stage=stage,
    )

    return synthesized.strip()
