"""Shared helpers for non-music enrichment providers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from bs4 import BeautifulSoup

from apps.shared.url_validator import async_safe_fetch as shared_async_safe_fetch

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


def _extract_meta(soup: BeautifulSoup, *names: str) -> str:
    for name in names:
        tag = soup.find("meta", attrs={"name": name}) or soup.find("meta", attrs={"property": name})
        if tag and tag.get("content"):
            return str(tag.get("content")).strip()
    return ""


def _first_known_url(entity: dict[str, Any], key: str) -> str | None:
    known_urls = entity.get("known_urls", {})
    if isinstance(known_urls, dict):
        value = known_urls.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def resolve_safe_fetch() -> SafeFetchCallable:
    """
    Return the fetch function, preferring the compatibility module symbol.

    This preserves monkeypatch compatibility for callers patching
    `non_music_providers.async_safe_fetch`.
    """
    try:
        from apps.pipeline.enrichment.services import non_music_providers as compatibility_module

        candidate = getattr(compatibility_module, "async_safe_fetch", None)
        if callable(candidate):
            return candidate
    except Exception:
        pass
    return shared_async_safe_fetch
