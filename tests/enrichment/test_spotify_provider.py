"""Tests for Spotify provider scoring outputs."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
from local_pulse.pipeline.enrichment.services.spotify_provider import SpotifyEnrichmentProvider


def test_spotify_payload_includes_match_score_and_confidence() -> None:
    provider = object.__new__(SpotifyEnrichmentProvider)
    provider._validator = EntityValidator()

    payload = provider._build_spotify_payload(
        "https://open.spotify.com/artist/123",
        {
            "id": "spotify123",
            "name": "Safiya Bashir",
            "followers": {"total": 2500},
            "popularity": 42,
            "genres": ["house"],
        },
        "Safiya Bashir",
    )

    assert payload["id"] == "spotify123"
    assert payload["match_confidence"] == "exact"
    assert "match_score" in payload
    assert 0.0 <= payload["match_score"] <= 1.0


@pytest.mark.asyncio
async def test_spotify_enrich_candidates_are_json_serializable() -> None:
    provider = object.__new__(SpotifyEnrichmentProvider)
    provider._validator = EntityValidator()
    provider._extractor = MagicMock()
    provider._spotify_semaphore = asyncio.Semaphore(1)
    provider._extractor.is_spotify_profile_valid.return_value = True

    provider._search_spotify_artists = AsyncMock(
        return_value=[{"id": "1", "name": "Mari Froes"}]
    )
    provider._fetch_artist_payloads_batch = AsyncMock(return_value={})
    provider._fetch_artist_details = AsyncMock(
        return_value={
            "id": "1",
            "name": "Mari Froes",
            "match_confidence": "strong",
            "match_score": 0.85,
        }
    )

    entity = {"name": "Mari Froes", "entity_type": "artist"}
    enrichment = await provider.enrich(entity)

    assert enrichment is not None
    json.dumps(enrichment.provider_data)
    candidates = enrichment.provider_data.get("candidates", [])
    assert isinstance(candidates, list)
    assert all(candidate is not enrichment.provider_data for candidate in candidates)


@pytest.mark.asyncio
async def test_spotify_enrich_rejects_low_confidence_match() -> None:
    provider = object.__new__(SpotifyEnrichmentProvider)
    provider._validator = EntityValidator()
    provider._extractor = MagicMock()
    provider._spotify_semaphore = asyncio.Semaphore(1)
    provider._extractor.is_spotify_profile_valid.return_value = True

    provider._search_spotify_artists = MagicMock(return_value=[{"id": "1", "name": "Noise"}])
    provider._fetch_artist_payloads_batch = AsyncMock(return_value={})
    provider._fetch_artist_details = AsyncMock(
        return_value={
            "id": "1",
            "name": "Noise",
            "match_confidence": "none",
            "match_score": 0.2,
        }
    )

    entity = {"name": "Target Name", "entity_type": "artist"}
    enrichment = await provider.enrich(entity)

    assert enrichment is None
