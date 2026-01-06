"""URL fallback helpers for website scraping."""

import logging
from typing import Protocol

import httpx

from apps.shared.constants import (
    MIN_PATH_PART_LENGTH,
    WEBSITE_SCRAPER_MAX_REDIRECTS,
    WEBSITE_SCRAPER_TIMEOUT_SECONDS,
)
from apps.shared.url_validator import (
    URLValidationError,
    async_safe_fetch,
    extract_url_path_segments,
)

logger = logging.getLogger(__name__)


class AsyncFetcher(Protocol):
    async def __call__(
        self,
        url: str,
        *,
        timeout: int,
        max_redirects: int,
    ) -> httpx.Response: ...


async def _try_fallback_urls(
    url: str,
    poster_text: str,
    *,
    fetcher: AsyncFetcher = async_safe_fetch,
) -> httpx.Response | None:
    """
    Try fallback URLs when original fails (URL shorteners, dead links).

    Extracts domain hints from URL path and poster text, then tries
    common TLDs (.nl, .com, .org).

    Example: qr.link/e/Vogelfrei + poster has "VOGELFREI" -> try vogelfrei.nl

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
        logger.info("Trying fallback URL: %s", fallback_url)

        try:
            response = await fetcher(
                fallback_url,
                timeout=WEBSITE_SCRAPER_TIMEOUT_SECONDS,
                max_redirects=WEBSITE_SCRAPER_MAX_REDIRECTS,
            )
            response.raise_for_status()
            logger.info("Fallback successful: %s", response.url)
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
