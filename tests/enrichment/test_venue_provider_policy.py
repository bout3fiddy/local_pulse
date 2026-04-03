"""Tests for shared venue provider identity policy helpers."""

from local_pulse.pipeline.enrichment.services.venue_provider_policy import (
    VenueProviderIdentityPolicy,
)


def test_cached_provider_matches_value_uses_default_provider_fallback() -> None:
    policy = VenueProviderIdentityPolicy(default_provider="google_places")

    assert policy.cached_provider_matches_value(cached_data={}, current_provider="google_places")
    assert not policy.cached_provider_matches_value(cached_data={}, current_provider="other")


def test_cached_provider_matches_value_prefers_explicit_cached_provider() -> None:
    policy = VenueProviderIdentityPolicy()

    assert policy.cached_provider_matches_value(
        cached_data={"provider": "google_places"},
        current_provider="google_places",
    )
    assert not policy.cached_provider_matches_value(
        cached_data={"provider": "maps"},
        current_provider="google_places",
    )


def test_cached_provider_matches_value_none_provider_always_matches() -> None:
    policy = VenueProviderIdentityPolicy()

    assert policy.cached_provider_matches_value(
        cached_data={"provider": "anything"},
        current_provider=None,
    )
