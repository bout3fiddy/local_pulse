"""Shared helpers for non-music enrichment providers."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from local_pulse.shared.url_validator import URLValidationError
from local_pulse.shared.url_validator import async_safe_fetch as shared_async_safe_fetch

MIN_ENTITY_NAME_LENGTH = 3

EVENT_PLATFORM_DOMAINS: dict[str, str] = {
    "eventbrite.com": "eventbrite",
    "residentadvisor.net": "residentadvisor",
    "ticketmaster": "ticketmaster",
    "bandsintown.com": "bandsintown",
    "dice.fm": "dice",
    "meetup.com": "meetup",
    "universe.com": "universe",
}

SafeFetchCallable = Callable[..., Awaitable[httpx.Response]]


def _first_known_url(entity: dict[str, Any], key: str) -> str | None:
    known_urls = entity.get("known_urls", {})
    if isinstance(known_urls, dict):
        value = known_urls.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


async def fetch_with_policy(
    url: str,
    *,
    timeout_seconds: float,
    logger: logging.Logger,
    failure_label: str,
) -> httpx.Response | None:
    """Fetch URL using shared policy for expected validation/network failures."""
    try:
        response = await shared_async_safe_fetch(url, timeout=int(timeout_seconds))
        response.raise_for_status()
        return response
    except (URLValidationError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        logger.warning("%s fetch failed for %s: %s", failure_label, url, exc)
        return None
