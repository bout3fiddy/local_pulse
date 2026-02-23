"""Wikipedia enrichment provider."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import httpx

from apps.pipeline.enrichment.protocols import EnrichmentData
from apps.pipeline.enrichment.services.non_music_provider_common import (
    MIN_ENTITY_NAME_LENGTH,
    resolve_safe_fetch,
)
from apps.shared.entity_types import EntityType
from apps.shared.settings import settings
from apps.shared.url_validator import URLValidationError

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

        try:
            response = await resolve_safe_fetch()(url, timeout=int(self._timeout))
            response.raise_for_status()
            data = response.json()
        except (URLValidationError, httpx.RequestError, httpx.HTTPStatusError) as exc:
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
