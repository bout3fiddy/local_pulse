"""Tests for venue lookup provider factory."""

from unittest.mock import MagicMock, patch

import pytest

from apps.enrichment.extractors.places_factory import (
    PlacesProviderError,
    create_places_extractor,
    normalize_provider,
    resolve_provider,
)


def test_normalize_provider() -> None:
    assert normalize_provider("GOOGLE_PLACES") == "google_places"
    assert normalize_provider("photon") == "photon"
    assert normalize_provider(" unknown ") is None


def test_resolve_provider_prefers_explicit() -> None:
    assert (
        resolve_provider(
            "photon",
            google_places_api_key="key",
            photon_api_url="http://localhost:2322",
        )
        == "photon"
    )


def test_resolve_provider_falls_back_to_google_places() -> None:
    assert (
        resolve_provider(
            None,
            google_places_api_key="key",
            photon_api_url=None,
        )
        == "google_places"
    )


def test_resolve_provider_falls_back_to_photon() -> None:
    assert (
        resolve_provider(
            None,
            google_places_api_key=None,
            photon_api_url="http://localhost:2322",
        )
        == "photon"
    )


def test_create_places_extractor_google_places_requires_key() -> None:
    with pytest.raises(PlacesProviderError, match="GOOGLE_PLACES_API_KEY"):
        create_places_extractor(
            "google_places",
            google_places_api_key=None,
            photon_api_url=None,
            photon_timeout_seconds=10.0,
            photon_language=None,
        )


def test_create_places_extractor_photon_requires_url() -> None:
    with pytest.raises(PlacesProviderError, match="PHOTON_API_URL"):
        create_places_extractor(
            "photon",
            google_places_api_key=None,
            photon_api_url=None,
            photon_timeout_seconds=10.0,
            photon_language=None,
        )


def test_create_places_extractor_returns_google_places() -> None:
    extractor = MagicMock()
    with patch(
        "apps.enrichment.extractors.places_factory.GooglePlacesExtractor",
        return_value=extractor,
    ):
        result = create_places_extractor(
            "google_places",
            google_places_api_key="key",
            photon_api_url=None,
            photon_timeout_seconds=10.0,
            photon_language=None,
        )

    assert result is extractor


def test_create_places_extractor_returns_photon() -> None:
    extractor = MagicMock()
    with patch(
        "apps.enrichment.extractors.places_factory.PhotonExtractor",
        return_value=extractor,
    ):
        result = create_places_extractor(
            "photon",
            google_places_api_key=None,
            photon_api_url="http://localhost:2322",
            photon_timeout_seconds=10.0,
            photon_language="en",
        )

    assert result is extractor
