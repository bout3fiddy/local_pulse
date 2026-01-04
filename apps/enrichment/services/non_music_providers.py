"""
Non-music enrichment providers for entity metadata.

Provides lightweight, low-cost enrichment for entities that are not served
by Spotify (websites, Instagram, Wikipedia, and event platforms).
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from apps.enrichment.protocols import EnrichmentData
from apps.shared.entity_types import EntityType
from apps.shared.http_client import async_http_client
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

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


class WebsiteMetadataEnrichmentProvider:
    """Fetch OpenGraph/meta description for entities with known websites."""

    def __init__(self, timeout: float | None = None) -> None:
        self._timeout = timeout or settings.website_metadata_timeout_seconds

    @property
    def provider_name(self) -> str:
        return "website_metadata"

    def can_enrich(self, entity_type: str) -> bool:
        return not EntityType.normalize(entity_type).is_venue

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,  # noqa: ARG002
        run_id: str | None = None,  # noqa: ARG002
        stage: str | None = None,  # noqa: ARG002
    ) -> EnrichmentData | None:
        website_url = _first_known_url(entity, "website")
        if not website_url:
            return None

        try:
            async with async_http_client(timeout=self._timeout) as client:
                response = await client.get(website_url)
                response.raise_for_status()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            logger.warning("Website metadata fetch failed for %s: %s", website_url, exc)
            return None

        soup = BeautifulSoup(response.text, "html.parser")
        title = _extract_meta(soup, "og:title", "twitter:title") or (
            soup.title.string.strip() if soup.title and soup.title.string else ""
        )
        description = _extract_meta(
            soup,
            "description",
            "og:description",
            "twitter:description",
        )

        if not title and not description:
            return None

        return EnrichmentData(
            description=description or "",
            provider_data={"url": website_url, "title": title, "description": description},
            provider_name=self.provider_name,
        )

    def get_extractor(self) -> None:
        return None


class InstagramEnrichmentProvider:
    """Normalize Instagram URLs from known entity data."""

    @property
    def provider_name(self) -> str:
        return "instagram"

    def can_enrich(self, entity_type: str) -> bool:
        return not EntityType.normalize(entity_type).is_venue

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,  # noqa: ARG002
        run_id: str | None = None,  # noqa: ARG002
        stage: str | None = None,  # noqa: ARG002
    ) -> EnrichmentData | None:
        instagram_url = _first_known_url(entity, "instagram")
        if not instagram_url:
            return None

        return EnrichmentData(
            description="",
            provider_data={"url": instagram_url},
            provider_name=self.provider_name,
        )

    def get_extractor(self) -> None:
        return None


class WikipediaEnrichmentProvider:
    """Fetch Wikipedia summary for entities with likely pages."""

    def __init__(
        self,
        api_url: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self._api_url = (api_url or settings.wikipedia_api_url).rstrip("/")
        self._timeout = timeout or settings.wikipedia_timeout_seconds

    @property
    def provider_name(self) -> str:
        return "wikipedia"

    def can_enrich(self, entity_type: str) -> bool:
        normalized = EntityType.normalize(entity_type)
        return not normalized.is_venue and not normalized.is_musical

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,  # noqa: ARG002
        run_id: str | None = None,  # noqa: ARG002
        stage: str | None = None,  # noqa: ARG002
    ) -> EnrichmentData | None:
        name = entity.get("name", "")
        if not isinstance(name, str) or len(name.strip()) < MIN_ENTITY_NAME_LENGTH:
            return None

        url = f"{self._api_url}/{quote(name.strip())}"

        try:
            async with async_http_client(timeout=self._timeout) as client:
                response = await client.get(url)
                response.raise_for_status()
                data = response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            logger.warning("Wikipedia fetch failed for %s: %s", name, exc)
            return None

        summary = data.get("extract")
        if not isinstance(summary, str) or not summary.strip():
            return None

        wiki_url = None
        content_urls = data.get("content_urls", {})
        if isinstance(content_urls, dict):
            desktop = content_urls.get("desktop", {})
            if isinstance(desktop, dict):
                wiki_url = desktop.get("page")

        return EnrichmentData(
            description=summary.strip(),
            provider_data={"url": wiki_url or url, "summary": summary},
            provider_name=self.provider_name,
        )

    def get_extractor(self) -> None:
        return None


class EventPlatformEnrichmentProvider:
    """Detect known event platform URLs and surface them as social links."""

    @property
    def provider_name(self) -> str:
        return "event_platform"

    def can_enrich(self, entity_type: str) -> bool:
        return not EntityType.normalize(entity_type).is_venue

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,  # noqa: ARG002
        run_id: str | None = None,  # noqa: ARG002
        stage: str | None = None,  # noqa: ARG002
    ) -> EnrichmentData | None:
        known_urls = entity.get("known_urls", {})
        if not isinstance(known_urls, dict):
            return None

        for url in known_urls.values():
            if not isinstance(url, str):
                continue
            for domain, platform in EVENT_PLATFORM_DOMAINS.items():
                if domain in url.lower():
                    return EnrichmentData(
                        description="",
                        provider_data={"url": url, "platform": platform},
                        provider_name=self.provider_name,
                    )

        return None

    def get_extractor(self) -> None:
        return None
