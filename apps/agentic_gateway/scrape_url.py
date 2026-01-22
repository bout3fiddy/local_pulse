from __future__ import annotations

from dataclasses import asdict
from typing import Any

from apps.pipeline.enrichment.scrapers.website_scraper_extract import _extract_structured_page
from apps.pipeline.enrichment.scrapers.website_scraper_security import async_safe_fetch


async def scrape_url(url: str) -> dict[str, Any]:
    """Deterministically fetch + extract a webpage.

    Returns:
      - url (final)
      - excerpt (compact LLM-ready excerpt)
      - extraction (structured hints: json-ld events, ticket urls, etc.)
    """
    final_url, html_bytes = await async_safe_fetch(url)
    page = _extract_structured_page(final_url, html_bytes)
    return {
        "url": page.url,
        "excerpt": page.excerpt,
        "extraction": asdict(page.extraction),
    }
