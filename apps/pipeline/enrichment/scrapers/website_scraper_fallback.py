"""URL fallback helpers for website scraping."""

import logging
from dataclasses import dataclass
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
FALLBACK_TLD_REGISTRY = (".com", ".org", ".net", ".io", ".co")


class AsyncFetcher(Protocol):
    async def __call__(
        self,
        url: str,
        *,
        timeout: int,
        max_redirects: int,
    ) -> httpx.Response: ...


@dataclass(frozen=True)
class FallbackCandidate:
    url: str
    domain_hint: str
    tld: str


def _extract_domain_hint(url: str, poster_text: str) -> str | None:
    path_parts = extract_url_path_segments(url)
    poster_text_lower = poster_text.lower()
    for part in path_parts:
        if len(part) > MIN_PATH_PART_LENGTH and part.lower() in poster_text_lower:
            return part.lower()
    return None


def _build_fallback_candidates(domain_hint: str) -> list[FallbackCandidate]:
    return [
        FallbackCandidate(
            url=f"https://www.{domain_hint}{tld}",
            domain_hint=domain_hint,
            tld=tld,
        )
        for tld in FALLBACK_TLD_REGISTRY
    ]


async def _try_fetch_candidate(
    candidate: FallbackCandidate,
    *,
    fetcher: AsyncFetcher,
) -> httpx.Response | None:
    logger.info("Trying fallback URL: %s", candidate.url)
    try:
        response = await fetcher(
            candidate.url,
            timeout=WEBSITE_SCRAPER_TIMEOUT_SECONDS,
            max_redirects=WEBSITE_SCRAPER_MAX_REDIRECTS,
        )
        response.raise_for_status()
        logger.info("Fallback successful: %s", response.url)
        return response
    except URLValidationError as exc:
        logger.debug("Fallback URL blocked by security policy: %s - %s", candidate.url, exc)
        return None
    except Exception as exc:
        # Expected for many candidates because most domains will not resolve.
        logger.debug(
            "Fallback URL failed (expected for non-existent domains): %s - %s",
            candidate.url,
            exc,
        )
        return None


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
    domain_hint = _extract_domain_hint(url, poster_text)
    if not domain_hint:
        logger.debug("No domain hint found in URL path for fallback")
        return None

    for candidate in _build_fallback_candidates(domain_hint):
        response = await _try_fetch_candidate(candidate, fetcher=fetcher)
        if response is not None:
            return response

    return None
