"""Factory helpers for venue lookup providers."""

from __future__ import annotations

from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.enrichment.extractors.photon_extractor import PhotonExtractor
from apps.enrichment.protocols import PlacesExtractorProtocol

SUPPORTED_VENUE_PROVIDERS = {"google_places", "photon"}


class PlacesProviderError(ValueError):
    """Raised when venue provider configuration is invalid."""

    pass


def normalize_provider(provider: str | None) -> str | None:
    if not provider:
        return None
    normalized = provider.strip().lower()
    if normalized in SUPPORTED_VENUE_PROVIDERS:
        return normalized
    return None


def resolve_provider(
    provider: str | None,
    *,
    google_places_api_key: str | None,
    photon_api_url: str | None,
) -> str | None:
    resolved = normalize_provider(provider)
    if resolved:
        return resolved

    if google_places_api_key:
        return "google_places"
    if photon_api_url:
        return "photon"
    return None


def create_places_extractor(
    provider: str | None,
    *,
    google_places_api_key: str | None,
    photon_api_url: str | None,
    photon_timeout_seconds: float,
    photon_language: str | None,
) -> PlacesExtractorProtocol | None:
    """
    Create a venue lookup extractor based on provider configuration.

    @param provider: Provider identifier (google_places, photon)
    @param google_places_api_key: Google Places API key
    @param photon_api_url: Photon base URL
    @param photon_timeout_seconds: Photon request timeout
    @param photon_language: Photon language hint
    @return: Places extractor instance or None
    """
    resolved = resolve_provider(
        provider,
        google_places_api_key=google_places_api_key,
        photon_api_url=photon_api_url,
    )

    if resolved == "google_places":
        if not google_places_api_key:
            raise PlacesProviderError("Google Places provider requires GOOGLE_PLACES_API_KEY")
        return GooglePlacesExtractor(api_key=google_places_api_key)

    if resolved == "photon":
        if not photon_api_url:
            raise PlacesProviderError("Photon provider requires PHOTON_API_URL")
        return PhotonExtractor(
            api_url=photon_api_url,
            timeout=photon_timeout_seconds,
            language=photon_language,
        )

    return None
