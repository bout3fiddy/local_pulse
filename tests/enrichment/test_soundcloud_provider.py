"""Focused tests for SoundCloud enrichment provider behavior."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.extractors.soundcloud_errors import SoundCloudResponseError
from local_pulse.pipeline.enrichment.services import (
    soundcloud_provider as soundcloud_provider_module,
)
from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
from local_pulse.pipeline.enrichment.services.soundcloud_provider import (
    SoundCloudEnrichmentProvider,
)


def test_provider_can_enrich_and_extractor_property() -> None:
    extractor = MagicMock()
    provider = SoundCloudEnrichmentProvider(soundcloud_extractor=extractor)

    assert provider.extractor is extractor
    assert provider.can_enrich("dj") is True
    assert provider.can_enrich("venue") is False


@pytest.mark.asyncio
async def test_enrich_happy_path_refreshes_best_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = MagicMock()
    extractor.search_users = AsyncMock(return_value=[{"id": "101", "username": "Exact Artist"}])
    provider = SoundCloudEnrichmentProvider(
        soundcloud_extractor=extractor,
        entity_validator=EntityValidator(),
    )

    monkeypatch.setattr(provider, "_try_user_provided_url", AsyncMock(return_value=None))
    initial_payload = {
        "user_id": "101",
        "username": "Exact Artist",
        "match_confidence": "high",
        "match_score": 0.91,
        "top_tracks": [],
    }
    enriched_payload = {
        "user_id": "101",
        "username": "Exact Artist",
        "match_confidence": "high",
        "match_score": 0.96,
        "top_tracks": [{"title": "Track"}],
    }

    monkeypatch.setattr(
        soundcloud_provider_module,
        "gather_candidate_payloads",
        AsyncMock(return_value=[initial_payload]),
    )
    monkeypatch.setattr(
        soundcloud_provider_module,
        "filter_confident_candidates",
        lambda payloads, _matcher: list(payloads),
    )
    monkeypatch.setattr(
        soundcloud_provider_module,
        "select_best_candidate",
        lambda payloads, **_kwargs: payloads[0] if payloads else None,
    )
    monkeypatch.setattr(
        soundcloud_provider_module,
        "replace_candidate",
        lambda payloads, replacement, identifier_key: [
            replacement
            if payload.get(identifier_key) == replacement.get(identifier_key)
            else payload
            for payload in payloads
        ],
    )
    monkeypatch.setattr(provider, "_fetch_user_details", AsyncMock(return_value=enriched_payload))

    result = await provider.enrich({"name": "Exact Artist"})

    assert result is not None
    assert result.provider_name == "soundcloud"
    assert result.provider_data["top_tracks"] == [{"title": "Track"}]
    assert result.provider_data["candidates"][0]["user_id"] == "101"
    assert provider._fetch_user_details.await_count == 1  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_enrich_re_raises_soundcloud_response_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = MagicMock()
    extractor.search_users = AsyncMock(return_value=[{"id": "1", "username": "Artist"}])
    provider = SoundCloudEnrichmentProvider(soundcloud_extractor=extractor)

    monkeypatch.setattr(provider, "_try_user_provided_url", AsyncMock(return_value=None))
    monkeypatch.setattr(
        soundcloud_provider_module,
        "gather_candidate_payloads",
        AsyncMock(side_effect=SoundCloudResponseError("invalid response")),
    )

    with pytest.raises(SoundCloudResponseError, match="invalid response"):
        await provider.enrich({"name": "Artist"})


@pytest.mark.asyncio
async def test_enrich_returns_none_on_unexpected_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = MagicMock()
    extractor.search_users = AsyncMock(return_value=[{"id": "1", "username": "Artist"}])
    provider = SoundCloudEnrichmentProvider(soundcloud_extractor=extractor)

    monkeypatch.setattr(provider, "_try_user_provided_url", AsyncMock(return_value=None))
    monkeypatch.setattr(
        soundcloud_provider_module,
        "gather_candidate_payloads",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    assert await provider.enrich({"name": "Artist"}) is None


@pytest.mark.asyncio
async def test_try_user_provided_url_validation_and_fallback_scan() -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    provider._validator = EntityValidator()
    provider._details_semaphore = asyncio.Semaphore(1)
    provider._extractor = MagicMock()
    provider._extractor.resolve_url = AsyncMock(
        return_value={
            "id": 22,
            "username": "Artist",
            "permalink": "artist",
            "followers_count": 5,
        }
    )
    provider._extractor.get_oembed = AsyncMock(return_value={"url": "https://embed"})
    provider._extractor.profile_scorer.compute_match_score = MagicMock(return_value=0.82)

    invalid_known = await provider._try_user_provided_url(  # noqa: SLF001
        {"name": "Artist", "known_urls": {"soundcloud": "https://example.com/not-soundcloud"}},
        poster_id=None,
        run_id=None,
        stage=None,
    )
    assert invalid_known is None
    provider._extractor.resolve_url.assert_not_awaited()

    resolved = await provider._try_user_provided_url(  # noqa: SLF001
        {
            "name": "Artist",
            "user_provided_urls": [
                "https://example.com/not-soundcloud",
                "https://soundcloud.com/artist",
            ],
        },
        poster_id="poster-1",
        run_id="run-1",
        stage="stage-1",
    )
    assert resolved is not None
    assert resolved.provider_data["url"] == "https://soundcloud.com/artist"


@pytest.mark.asyncio
async def test_fetch_user_details_uses_track_fallback_paths() -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    provider._extractor = MagicMock()
    provider._extractor.get_user_tracks = AsyncMock(side_effect=RuntimeError("tracks failed"))
    provider._extractor.search_tracks = AsyncMock(return_value=[{"title": "Fallback Track"}])
    provider._build_soundcloud_payload = AsyncMock(return_value={"ok": True})

    result = await provider._fetch_user_details(  # noqa: SLF001
        {"urn": "soundcloud:users:77"},
        "Artist",
        allow_fallback_tracks=True,
        poster_id=None,
        run_id=None,
        stage=None,
    )
    assert result == {"ok": True}
    provider._extractor.search_tracks.assert_awaited_once()

    provider._extractor.get_user_tracks = AsyncMock(return_value=[])
    provider._extractor.search_tracks = AsyncMock(side_effect=RuntimeError("fallback failed"))
    provider._build_soundcloud_payload = AsyncMock(return_value={"ok": "empty"})
    result_with_failed_fallback = await provider._fetch_user_details(  # noqa: SLF001
        {"id": "88"},
        "Artist",
        allow_fallback_tracks=True,
        poster_id=None,
        run_id=None,
        stage=None,
    )
    assert result_with_failed_fallback == {"ok": "empty"}


@pytest.mark.asyncio
async def test_build_soundcloud_payload_nested_profile_and_extract_user_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    provider._validator = EntityValidator()
    provider._extractor = MagicMock()
    provider._extractor.profile_scorer.compute_match_score = MagicMock(return_value=0.8822)
    provider._extractor.get_oembed = AsyncMock(side_effect=RuntimeError("oembed down"))

    monkeypatch.setattr(
        soundcloud_provider_module.settings,
        "soundcloud_web_base_url",
        "https://soundcloud.test",
    )

    payload = await provider._build_soundcloud_payload(  # noqa: SLF001
        {
            "user": {
                "id": 7,
                "urn": "soundcloud:users:7",
                "username": "Nested",
                "full_name": "",
                "permalink": "nested",
            }
        },
        "Nested",
        source="api",
    )
    assert payload["url"] == "https://soundcloud.test/nested"
    assert payload["embed"] == {}
    assert payload["match_score"] == 0.8822

    assert provider._extract_user_id({"id": "99"}) == "99"  # noqa: SLF001
    assert provider._extract_user_id({"urn": "soundcloud:users:12345"}) == "12345"  # noqa: SLF001
    assert provider._extract_user_id({"urn": "soundcloud:users:not-a-number"}) is None  # noqa: SLF001
