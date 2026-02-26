"""Tests for SoundCloud extractor helpers."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from local_pulse.pipeline.enrichment.extractors.soundcloud_errors import (
    SoundCloudAPIError,
    SoundCloudConfigurationError,
    SoundCloudRequestError,
    SoundCloudResponseError,
)
from local_pulse.pipeline.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor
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


def test_soundcloud_extractor_validate_config_requires_all_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_extractor.settings.soundcloud_client_id",
        None,
    )
    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_extractor.settings.soundcloud_client_secret",
        None,
    )
    monkeypatch.setattr(
        "local_pulse.pipeline.enrichment.extractors.soundcloud_extractor.settings.soundcloud_oembed_url",
        None,
    )

    with pytest.raises(SoundCloudConfigurationError, match="Client ID is required"):
        SoundCloudExtractor(client_id=None, client_secret="secret", oembed_url="https://oembed.test")

    with pytest.raises(SoundCloudConfigurationError, match="Client Secret is required"):
        SoundCloudExtractor(client_id="id", client_secret=None, oembed_url="https://oembed.test")

    with pytest.raises(SoundCloudConfigurationError, match="oEmbed URL is required"):
        SoundCloudExtractor(client_id="id", client_secret="secret", oembed_url=None)


@pytest.mark.asyncio
async def test_soundcloud_extractor_search_validates_query_and_limit() -> None:
    extractor = SoundCloudExtractor(
        client_id="id",
        client_secret="secret",
        oembed_url="https://oembed.test",
    )
    object.__setattr__(extractor, "_run_tracked_operation", AsyncMock(return_value=([], 0.1)))

    with pytest.raises(SoundCloudAPIError, match="Search query cannot be empty"):
        await extractor.search_users("   ")
    with pytest.raises(SoundCloudAPIError, match="Search limit must be between 1 and 200"):
        await extractor.search_tracks("query", limit=0)


@pytest.mark.asyncio
async def test_soundcloud_extractor_run_methods_return_tracked_results() -> None:
    extractor = SoundCloudExtractor(
        client_id="id",
        client_secret="secret",
        oembed_url="https://oembed.test",
    )
    object.__setattr__(extractor, "_run_tracked_operation", AsyncMock(side_effect=[([{"id": 1}], 0.1), ({"id": 2}, 0.1), ([{"id": 3}], 0.1)]))

    users = await extractor.search_users("artist")
    resolved = await extractor.resolve_url("https://soundcloud.com/artist")
    tracks = await extractor.get_user_tracks("123")

    assert users == [{"id": 1}]
    assert resolved == {"id": 2}
    assert tracks == [{"id": 3}]


@pytest.mark.asyncio
async def test_soundcloud_extractor_get_oembed_success_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = SoundCloudExtractor(
        client_id="id",
        client_secret="secret",
        oembed_url="https://oembed.test",
    )

    class _Client:
        async def __aenter__(self) -> "_Client":
            return self

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

        async def get(self, _url: str, **_kwargs: object) -> httpx.Response:
            return httpx.Response(
                status_code=200,
                json={"html": '<iframe src="https://w.soundcloud.com/player/?url=x"></iframe>'},
                request=httpx.Request("GET", "https://oembed.test"),
            )

    from local_pulse.pipeline.enrichment.extractors import soundcloud_extractor as extractor_module

    monkeypatch.setattr(extractor_module, "async_http_client", lambda timeout: _Client())
    parsed = await extractor.get_oembed("https://soundcloud.com/test/track")
    assert "url" in parsed

    with pytest.raises(SoundCloudRequestError, match="cannot be empty"):
        await extractor.get_oembed("")

    class _FailingClient(_Client):
        async def get(self, _url: str, **_kwargs: object) -> httpx.Response:
            raise httpx.RequestError("boom", request=httpx.Request("GET", "https://oembed.test"))

    monkeypatch.setattr(extractor_module, "async_http_client", lambda timeout: _FailingClient())
    with pytest.raises(SoundCloudRequestError, match="request failed"):
        await extractor.get_oembed("https://soundcloud.com/test/track")

    class _InvalidPayloadClient(_Client):
        async def get(self, _url: str, **_kwargs: object) -> httpx.Response:
            return httpx.Response(
                status_code=200,
                json=["not", "a", "mapping"],
                request=httpx.Request("GET", "https://oembed.test"),
            )

    monkeypatch.setattr(extractor_module, "async_http_client", lambda timeout: _InvalidPayloadClient())
    with pytest.raises(SoundCloudResponseError, match="response schema invalid"):
        await extractor.get_oembed("https://soundcloud.com/test/track")


@pytest.mark.asyncio
async def test_soundcloud_provider_try_user_provided_url_and_payload_build() -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    provider._validator = EntityValidator()
    provider._details_semaphore = asyncio.Semaphore(1)
    provider._extractor = MagicMock()
    provider._extractor.resolve_url = AsyncMock(
        return_value={
            "id": 10,
            "username": "Artist",
            "permalink": "artist",
            "followers_count": 10,
        }
    )
    provider._extractor.get_oembed = AsyncMock(return_value={"url": "https://embed"})
    provider._extractor.profile_scorer.compute_match_score = MagicMock(return_value=0.91)

    payload = await provider._try_user_provided_url(  # noqa: SLF001
        {"name": "Artist", "known_urls": {"soundcloud": "https://soundcloud.com/artist"}},
        poster_id=None,
        run_id=None,
        stage=None,
    )

    assert payload is not None
    assert payload.provider_name == "soundcloud"
    assert payload.provider_data["url"] == "https://soundcloud.com/artist"
    assert payload.provider_data["match_score"] == 0.91


def test_soundcloud_provider_match_and_confidence_helpers() -> None:
    provider = object.__new__(SoundCloudEnrichmentProvider)
    provider._validator = EntityValidator()

    users = [
        {"username": "Exact Artist", "id": 1},
        {"username": "Another", "id": 2},
    ]
    match = provider._find_best_match(users, "Exact Artist")  # noqa: SLF001
    assert match is not None
    assert match["id"] == 1

    assert provider._is_confident_match({"match_confidence": None, "match_score": 1.0}) is False  # noqa: SLF001
    assert provider._is_confident_match({"match_confidence": "high", "match_score": "bad"}) is False  # noqa: SLF001
    assert provider._is_confident_match({"match_confidence": "high", "match_score": 0.95}) is True  # noqa: SLF001


@pytest.mark.asyncio
async def test_soundcloud_extractor_executes_query_service_operations_and_passes_context() -> None:
    extractor = SoundCloudExtractor(
        client_id="id",
        client_secret="secret",
        oembed_url="https://oembed.test",
    )

    class _QueryService:
        async def search_users(self, *, query: str, limit: int) -> list[dict[str, object]]:
            return [{"query": query, "limit": limit}]

        async def search_tracks(self, *, query: str, limit: int) -> list[dict[str, object]]:
            return [{"track_query": query, "limit": limit}]

        async def resolve_url(self, url: str) -> dict[str, str]:
            return {"url": url}

        async def get_user_tracks(self, *, user_id: str | int, limit: int) -> list[dict[str, object]]:
            return [{"user_id": user_id, "limit": limit}]

    observed_kwargs: list[dict[str, object]] = []

    async def _tracked_operation(**kwargs: object) -> tuple[object, float]:
        observed_kwargs.append(kwargs)
        operation = kwargs["operation"]
        return await operation(), 0.1  # type: ignore[misc]

    object.__setattr__(extractor, "_query_service", _QueryService())
    object.__setattr__(extractor, "_run_tracked_operation", _tracked_operation)

    users = await extractor.search_users(
        "artist",
        limit=4,
        poster_id="poster",
        run_id="run",
        stage="stage",
    )
    tracks = await extractor.search_tracks("song", limit=2, poster_id="poster", run_id="run", stage="stage")
    resolved = await extractor.resolve_url(
        "https://soundcloud.com/artist",
        poster_id="poster",
        run_id="run",
        stage="stage",
    )
    user_tracks = await extractor.get_user_tracks(
        "123",
        limit=3,
        poster_id="poster",
        run_id="run",
        stage="stage",
    )

    assert users == [{"query": "artist", "limit": 4}]
    assert tracks == [{"track_query": "song", "limit": 2}]
    assert resolved == {"url": "https://soundcloud.com/artist"}
    assert user_tracks == [{"user_id": "123", "limit": 3}]
    assert len(observed_kwargs) == 4
    assert observed_kwargs[0]["poster_id"] == "poster"
    assert observed_kwargs[0]["run_id"] == "run"
    assert observed_kwargs[0]["stage"] == "stage"
    assert extractor.profile_scorer is not None


@pytest.mark.asyncio
async def test_soundcloud_extractor_rejects_blank_track_query_and_blank_resolve_url() -> None:
    extractor = SoundCloudExtractor(
        client_id="id",
        client_secret="secret",
        oembed_url="https://oembed.test",
    )

    with pytest.raises(SoundCloudAPIError, match="Search query cannot be empty"):
        await extractor.search_tracks("   ")

    with pytest.raises(SoundCloudAPIError, match="Resolve URL cannot be empty"):
        await extractor.resolve_url("")


@pytest.mark.asyncio
async def test_soundcloud_extractor_get_oembed_forwards_optional_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extractor = SoundCloudExtractor(
        client_id="id",
        client_secret="secret",
        oembed_url="https://oembed.test",
    )
    captured_params: dict[str, object] = {}

    class _Client:
        async def __aenter__(self) -> "_Client":
            return self

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

        async def get(self, _url: str, **kwargs: object) -> httpx.Response:
            captured_params.update(kwargs.get("params", {}))
            return httpx.Response(
                status_code=200,
                json={"html": '<iframe src="https://w.soundcloud.com/player/?url=x"></iframe>'},
                request=httpx.Request("GET", "https://oembed.test"),
            )

    from local_pulse.pipeline.enrichment.extractors import soundcloud_extractor as extractor_module

    monkeypatch.setattr(extractor_module, "async_http_client", lambda timeout: _Client())
    await extractor.get_oembed(
        "https://soundcloud.com/test/track",
        maxwidth="100%",
        maxheight=240,
    )

    assert captured_params["maxwidth"] == "100%"
    assert captured_params["maxheight"] == 240
