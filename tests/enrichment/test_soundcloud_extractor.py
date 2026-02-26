"""Tests for SoundCloud extractor helpers."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.extractors.soundcloud_result_parser import SoundCloudResultParser
from local_pulse.pipeline.enrichment.extractors.soundcloud_services import SoundCloudProfileScorer
from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
from local_pulse.pipeline.enrichment.services.soundcloud_provider import SoundCloudEnrichmentProvider


def test_parse_oembed_extracts_src() -> None:
    parser = SoundCloudResultParser()
    payload = {
        "html": (
            '<iframe width="100%" height="166" '
            'src="https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Ftest%2Ftrack"></iframe>'
        ),
        "height": 166,
        "width": "100%",
    }
    result = parser.parse_oembed(payload)
    assert result["url"] == "https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Ftest%2Ftrack"
    assert result["height"] == 166
    assert result["width"] == "100%"


def test_soundcloud_profile_score_uses_name_and_engagement() -> None:
    scorer = SoundCloudProfileScorer()
    profile = {
        "followers_count": 5000,
        "track_count": 25,
        "playlist_count": 2,
        "public_favorites_count": 200,
        "reposts_count": 10,
    }
    score = scorer.compute_match_score(1.0, profile)
    assert 0.0 < score <= 1.0


def test_soundcloud_url_validation() -> None:
    validator = EntityValidator()
    assert validator.is_valid_soundcloud_url("https://soundcloud.com/artist/track") is True
    assert validator.is_valid_soundcloud_url("https://example.com/artist") is False


def test_soundcloud_provider_extracts_user_id_from_urn() -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    user_id = provider._extract_user_id({"urn": "soundcloud:users:12345"})
    assert user_id == "12345"


@pytest.mark.asyncio
async def test_soundcloud_enrich_rejects_low_confidence_match() -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    provider._validator = EntityValidator()
    provider._details_semaphore = asyncio.Semaphore(1)
    provider._extractor = MagicMock()
    provider._extractor.search_users = AsyncMock(
        return_value=[{"id": "1", "username": "Noise"}]
    )

    provider._fetch_user_details = AsyncMock(
        return_value={
            "user_id": "1",
            "username": "Noise",
            "match_confidence": "none",
            "match_score": 0.1,
        }
    )

    entity = {"name": "Target Name", "entity_type": "artist"}
    enrichment = await provider.enrich(entity)

    assert enrichment is None
