"""Event platform URL enrichment provider."""

from __future__ import annotations

from typing import Any

from local_pulse.pipeline.enrichment.protocols import EnrichmentData
from local_pulse.pipeline.enrichment.services.non_music_provider_common import (
    EVENT_PLATFORM_DOMAINS,
)
from local_pulse.shared.entity_types import EntityType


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
