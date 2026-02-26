"""Shared provider identity policy for venue resolution and cache reuse."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.protocols import PlacesExtractorProtocol


@dataclass(frozen=True)
class VenueProviderIdentityPolicy:
    """Provider identity and cache-match semantics for venue enrichment."""

    default_provider: str = "google_places"

    def get_provider_value(self, places_extractor: PlacesExtractorProtocol | None) -> str | None:
        """Normalize provider identity from extractor objects/enums/strings."""
        if not places_extractor:
            return None
        provider = getattr(places_extractor, "provider", None)
        if provider is None:
            return None
        if isinstance(provider, str):
            return provider
        return getattr(provider, "value", None) or str(provider)

    def get_provider_label(self, places_extractor: PlacesExtractorProtocol | None) -> str:
        """Human-readable provider label for logging."""
        return self.get_provider_value(places_extractor) or "venue lookup"

    def cached_provider_matches(
        self,
        *,
        cached_data: dict[str, Any],
        places_extractor: PlacesExtractorProtocol | None,
    ) -> bool:
        """Whether cached payload provider can be reused for extractor context."""
        current_provider = self.get_provider_value(places_extractor)
        return self.cached_provider_matches_value(
            cached_data=cached_data,
            current_provider=current_provider,
        )

    def cached_provider_matches_value(
        self,
        *,
        cached_data: dict[str, Any],
        current_provider: str | None,
    ) -> bool:
        """Whether cached payload provider can be reused for provider id."""
        if not current_provider:
            return True
        cached_provider = cached_data.get("provider")
        if cached_provider:
            return cached_provider == current_provider
        return current_provider == self.default_provider
