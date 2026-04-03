"""Shared provider identity policy for venue resolution and cache reuse."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class VenueProviderIdentityPolicy:
    """Provider identity and cache-match semantics for venue enrichment."""

    default_provider: str = "google_places"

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
