"""Website metadata enrichment provider."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from bs4 import BeautifulSoup

from apps.pipeline.enrichment.protocols import EnrichmentData
from apps.pipeline.enrichment.services.non_music_provider_common import (
    _extract_meta,
    _first_known_url,
    resolve_safe_fetch,
)
from apps.shared.entity_types import EntityType
from apps.shared.settings import settings
from apps.shared.url_validator import URLValidationError

logger = logging.getLogger(__name__)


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
            response = await resolve_safe_fetch()(website_url, timeout=int(self._timeout))
            response.raise_for_status()
        except (URLValidationError, httpx.RequestError, httpx.HTTPStatusError) as exc:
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
