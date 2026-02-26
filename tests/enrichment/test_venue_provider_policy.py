"""Tests for shared venue provider identity policy helpers."""

from dataclasses import dataclass

from local_pulse.pipeline.enrichment.services.venue_provider_policy import (
    VenueProviderIdentityPolicy,
)


@dataclass
class ProviderEnumStub:
    value: str


@dataclass
class PlacesExtractorStub:
    provider: object


def test_get_provider_value_supports_string_provider() -> None:
    policy = VenueProviderIdentityPolicy()
    extractor = PlacesExtractorStub(provider="google_places")

    assert policy.get_provider_value(extractor) == "google_places"


def test_get_provider_value_supports_enum_like_provider() -> None:
    policy = VenueProviderIdentityPolicy()
    extractor = PlacesExtractorStub(provider=ProviderEnumStub("maps"))

    assert policy.get_provider_value(extractor) == "maps"


def test_cached_provider_matches_value_uses_default_provider_fallback() -> None:
    policy = VenueProviderIdentityPolicy(default_provider="google_places")

    assert policy.cached_provider_matches_value(cached_data={}, current_provider="google_places")
    assert not policy.cached_provider_matches_value(cached_data={}, current_provider="other")


def test_cached_provider_matches_prefers_explicit_cached_provider() -> None:
    policy = VenueProviderIdentityPolicy()
    extractor = PlacesExtractorStub(provider="google_places")

    assert policy.cached_provider_matches(
        cached_data={"provider": "google_places"},
        places_extractor=extractor,
    )
    assert not policy.cached_provider_matches(
        cached_data={"provider": "maps"},
        places_extractor=extractor,
    )
