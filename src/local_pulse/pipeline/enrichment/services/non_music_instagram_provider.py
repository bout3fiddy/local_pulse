"""Instagram enrichment provider."""

from __future__ import annotations

from typing import Any

from local_pulse.pipeline.enrichment.protocols import EnrichmentData
from local_pulse.pipeline.enrichment.services.non_music_provider_common import _first_known_url
from local_pulse.shared.entity_types import EntityType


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
