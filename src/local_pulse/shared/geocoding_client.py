"""Provider-agnostic geocoding client protocol and factory."""

from typing import Any, Protocol

from local_pulse.shared.settings import settings


class GeocodingProvider(Protocol):
    """Protocol for venue/place autocomplete services."""

    async def autocomplete(
        self,
        *,
        query: str,
        max_results: int | None = None,
    ) -> list[dict[str, Any]]: ...


class GeocodingConfigurationError(RuntimeError):
    """Raised when the geocoding provider cannot be configured."""


def create_geocoding_provider(*, api_key: str) -> GeocodingProvider:
    """Instantiate the configured geocoding provider."""
    provider = settings.geocoding_provider
    if provider == "google_places":
        from local_pulse.integrations.google_places.autocomplete import (
            GooglePlacesAutocompleteExtractor,
        )

        return GooglePlacesAutocompleteExtractor(api_key=api_key)
    raise GeocodingConfigurationError(f"Unknown geocoding provider: {provider!r}")
