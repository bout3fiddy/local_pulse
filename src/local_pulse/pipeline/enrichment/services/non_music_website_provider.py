"""Website metadata enrichment provider."""

from __future__ import annotations

import logging
from typing import Any

from bs4 import BeautifulSoup

from local_pulse.pipeline.enrichment.protocols import EnrichmentData
from local_pulse.pipeline.enrichment.services.non_music_provider_common import (
    _extract_meta,
    _first_known_url,
    fetch_with_policy,
)
from local_pulse.shared.entity_types import EntityType
from local_pulse.shared.settings import settings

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

        response = await fetch_with_policy(
            website_url,
            timeout_seconds=self._timeout,
            logger=logger,
            failure_label="Website metadata",
        )
        if response is None:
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
