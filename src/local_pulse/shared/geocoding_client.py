"""Geocoding client factory."""

from local_pulse.shared.settings import settings


class GeocodingConfigurationError(RuntimeError):
    """Raised when the geocoding provider cannot be configured."""


def create_geocoding_provider(*, api_key: str):  # noqa: ANN201 — returns concrete provider
    """Instantiate the configured geocoding provider.

    Returns a ``GooglePlacesAutocompleteExtractor`` (the only implementation).
    The return type is not annotated to avoid importing the concrete class at
    module level; callers should duck-type or import the class themselves.
    """
    provider = settings.geocoding_provider
    if provider == "google_places":
        from local_pulse.integrations.google_places.autocomplete import (
            GooglePlacesAutocompleteExtractor,
        )

        return GooglePlacesAutocompleteExtractor(api_key=api_key)
    raise GeocodingConfigurationError(f"Unknown geocoding provider: {provider!r}")
