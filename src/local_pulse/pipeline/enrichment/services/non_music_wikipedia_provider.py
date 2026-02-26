"""Wikipedia enrichment provider."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

from local_pulse.pipeline.enrichment.protocols import EnrichmentData
from local_pulse.pipeline.enrichment.services.non_music_provider_common import (
    MIN_ENTITY_NAME_LENGTH,
    fetch_with_policy,
)
from local_pulse.shared.entity_types import EntityType
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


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

        response = await fetch_with_policy(
            url,
            timeout_seconds=self._timeout,
            logger=logger,
            failure_label="Wikipedia",
        )
        if response is None:
            return None
        data = response.json()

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
