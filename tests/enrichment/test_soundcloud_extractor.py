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
from local_pulse.pipeline.enrichment.extractors.soundcloud_result_parser import parse_oembed
from local_pulse.pipeline.enrichment.extractors.soundcloud_services import SoundCloudProfileScorer


def test_parse_oembed_extracts_src() -> None:
    payload = {
        "html": (
            '<iframe width="100%" height="166" '
            'src="https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Ftest%2Ftrack"></iframe>'
        ),
        "height": 166,
        "width": "100%",
    }
    result = parse_oembed(payload)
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
