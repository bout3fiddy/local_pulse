"""Tests for Spotify provider scoring outputs."""

from apps.enrichment.services.entity_validator import EntityValidator
from apps.enrichment.services.spotify_provider import SpotifyEnrichmentProvider


def test_spotify_payload_includes_match_score_and_confidence() -> None:
    provider = object.__new__(SpotifyEnrichmentProvider)
    provider._validator = EntityValidator()

    payload = provider._build_spotify_payload(
        "https://open.spotify.com/artist/123",
        {
            "name": "Safiya Bashir",
            "followers": {"total": 2500},
            "popularity": 42,
            "genres": ["house"],
        },
        "Safiya Bashir",
    )

    assert payload["match_confidence"] == "exact"
    assert "match_score" in payload
    assert 0.0 <= payload["match_score"] <= 1.0
