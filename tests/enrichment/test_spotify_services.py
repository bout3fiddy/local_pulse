"""Tests for Spotify service utilities."""

from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from local_pulse.pipeline.enrichment.constants import (
    SPOTIFY_OBSCURE_FOLLOWERS,
    SPOTIFY_OBSCURE_POPULARITY,
)
from local_pulse.pipeline.enrichment.extractors import spotify_service_query
from local_pulse.pipeline.enrichment.extractors.spotify_errors import (
    SpotifyAPIError,
    SpotifyRequestError,
    SpotifyResponseError,
)
from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser
from local_pulse.pipeline.enrichment.extractors.spotify_service_client import SpotifyClient
from local_pulse.pipeline.enrichment.extractors.spotify_service_query import SpotifyQueryService
from local_pulse.shared.constants import HTTP_UNAUTHORIZED

ARTIST_ID = "artist-123"
OTHER_ARTIST_ID = "artist-456"
TRACK_ID = "track-123"
ALBUM_ID = "album-123"
MARKET = "US"


@contextmanager
def dummy_sentry_scope():
    class DummyScope:
        def set_tag(self, *args: object, **kwargs: object) -> None:
            return None

        level = None

    yield DummyScope()


@pytest.fixture
def parser() -> MagicMock:
    parser = MagicMock()
    parser.get_current_timestamp.return_value = "2024-01-01T00:00:00Z"
    parser.process_artist_data.side_effect = (
        lambda artist, include_external=True: {
            "id": artist.get("id"),
            "name": artist.get("name"),
            "include_external": include_external,
        }
    )
    parser.process_album_data.side_effect = lambda album: {"id": album.get("id")}
    parser.process_track_data.side_effect = lambda track: {"id": track.get("id")}
    parser.is_profile_valid.return_value = True
    return parser


@pytest.fixture
def spotify_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def query_service(spotify_client: AsyncMock, parser: MagicMock) -> SpotifyQueryService:
    return SpotifyQueryService(client=spotify_client, parser=parser)


<<<<<<< Updated upstream
=======
def test_profile_valid_delegates_to_result_parser() -> None:
    valid_profile = {"id": ARTIST_ID, "top_tracks": {"tracks": [{"id": "t1"}]}}
    assert SpotifyResultParser.is_profile_valid(valid_profile) is True
    assert SpotifyResultParser.is_profile_valid(None) is False


>>>>>>> Stashed changes
@pytest.mark.asyncio
async def test_spotify_client_builds_search_params() -> None:
    token_manager = MagicMock()
    token_manager.get_access_token = AsyncMock(return_value="token")
    client = SpotifyClient(
        token_manager=token_manager,
        api_base_url="https://api.spotify.com/v1",
        timeout=10,
    )
    object.__setattr__(client, "_request", AsyncMock(return_value={}))

    await client.search_artists(query="query", limit=1, market=MARKET, include_external=True)

    client._request.assert_called_once_with(
        "GET",
        "/search",
        params={
            "q": "query",
            "type": "artist",
            "limit": 1,
            "market": MARKET,
            "include_external": "audio",
        },
    )


@pytest.mark.asyncio
async def test_spotify_client_retries_on_unauthorized() -> None:
    token_manager = MagicMock()
    token_manager.get_access_token = AsyncMock(return_value="token")
    client = SpotifyClient(
        token_manager=token_manager,
        api_base_url="https://api.spotify.com/v1",
        timeout=10,
    )
    execute_request = AsyncMock(
        side_effect=[
            SpotifyRequestError("unauthorized", status_code=HTTP_UNAUTHORIZED),
            {"ok": True},
        ]
    )
    object.__setattr__(client, "_execute_request", execute_request)

    result = await client._request("GET", "/artists/abc123")

    assert result == {"ok": True}
    assert execute_request.await_count == 2
    assert execute_request.await_args_list[0].kwargs["force_refresh"] is False
    assert execute_request.await_args_list[1].kwargs["force_refresh"] is True


@pytest.mark.asyncio
async def test_spotify_client_does_not_retry_non_unauthorized() -> None:
    token_manager = MagicMock()
    token_manager.get_access_token = AsyncMock(return_value="token")
    client = SpotifyClient(
        token_manager=token_manager,
        api_base_url="https://api.spotify.com/v1",
        timeout=10,
    )
    execute_request = AsyncMock(
        side_effect=SpotifyRequestError("failed", status_code=500)
    )
    object.__setattr__(client, "_execute_request", execute_request)

    with pytest.raises(SpotifyRequestError, match="failed"):
        await client._request("GET", "/artists/abc123")

    assert execute_request.await_count == 1


@pytest.mark.asyncio
async def test_spotify_client_getters_build_expected_params() -> None:
    token_manager = MagicMock()
    token_manager.get_access_token = AsyncMock(return_value="token")
    client = SpotifyClient(
        token_manager=token_manager,
        api_base_url="https://api.spotify.com/v1",
        timeout=10,
    )
    object.__setattr__(client, "_request", AsyncMock(return_value={}))

    await client.get_artist("artist-1")
    await client.get_artists(["artist-1", "artist-2"])
    await client.get_artist_albums(
        artist_id="artist-1",
        album_type="album",
        market="NL",
        limit=20,
        offset=5,
    )
    await client.get_artist_top_tracks(artist_id="artist-1", market="NL")
    await client.get_recommendations(artist_id="artist-1", limit=7)

    calls = client._request.await_args_list
    assert calls[0].args == ("GET", "/artists/artist-1")
    assert calls[1].kwargs["params"] == {"ids": "artist-1,artist-2"}
    assert calls[2].kwargs["params"] == {
        "include_groups": "album",
        "market": "NL",
        "limit": 20,
        "offset": 5,
    }
    assert calls[3].kwargs["params"] == {"market": "NL"}
    assert calls[4].kwargs["params"] == {"seed_artists": "artist-1", "limit": 7}


@pytest.mark.asyncio
async def test_spotify_client_send_request_wraps_httpx_request_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.pipeline.enrichment.extractors import spotify_service_client as client_module

    token_manager = MagicMock()
    token_manager.get_access_token = AsyncMock(return_value="token")
    client = SpotifyClient(
        token_manager=token_manager,
        api_base_url="https://api.spotify.com/v1",
        timeout=10,
    )

    class _FailingClient:
        async def __aenter__(self) -> "_FailingClient":
            return self

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

        async def request(self, method: str, url: str, **_kwargs: object) -> httpx.Response:
            raise httpx.RequestError("network down", request=httpx.Request(method, url))

    monkeypatch.setattr(client_module, "async_http_client", lambda timeout: _FailingClient())

    with pytest.raises(SpotifyRequestError, match="Spotify request failed"):
        await client._send_request(  # noqa: SLF001
            method="GET",
            url="https://api.spotify.com/v1/artists/artist-1",
            params=None,
            force_refresh=False,
        )


def test_spotify_client_parse_response_success_and_error() -> None:
    ok_response = httpx.Response(
        status_code=200,
        json={"ok": True},
        request=httpx.Request("GET", "https://api.spotify.com/v1/test"),
    )
    assert SpotifyClient._parse_response(ok_response) == {"ok": True}  # noqa: SLF001

    error_response = httpx.Response(
        status_code=404,
        json={"error": "not found"},
        request=httpx.Request("GET", "https://api.spotify.com/v1/test"),
    )
    with pytest.raises(SpotifyRequestError, match="HTTP 404") as exc_info:
        SpotifyClient._parse_response(error_response)  # noqa: SLF001
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_spotify_client_auth_headers_uses_token_manager() -> None:
    token_manager = MagicMock()
    token_manager.get_access_token = AsyncMock(return_value="token-abc")
    client = SpotifyClient(
        token_manager=token_manager,
        api_base_url="https://api.spotify.com/v1",
        timeout=10,
    )

    headers = await client._auth_headers(force_refresh=True)  # noqa: SLF001

    assert headers == {"Authorization": "Bearer token-abc"}
    token_manager.get_access_token.assert_awaited_once_with(force_refresh=True)


@pytest.mark.asyncio
async def test_search_artists_processes_results(
    query_service: SpotifyQueryService, spotify_client: AsyncMock, parser: MagicMock
) -> None:
    spotify_client.search_artists.return_value = {
        "artists": {"items": [{"id": ARTIST_ID}, {"id": OTHER_ARTIST_ID}]}
    }

    results = await query_service.search_artists(
        query="query",
        limit=2,
        market=MARKET,
        include_external=False,
    )

    assert len(results) == 2
    assert parser.process_artist_data.call_count == 2
    first_call_artist = parser.process_artist_data.call_args_list[0][0][0]
    assert first_call_artist["id"] == ARTIST_ID


@pytest.mark.asyncio
async def test_search_artists_wraps_spotify_exception(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.search_artists.side_effect = SpotifyRequestError("fail", status_code=500)

    with pytest.raises(SpotifyAPIError):
        await query_service.search_artists(
            query="query",
            limit=1,
            market=MARKET,
            include_external=True,
        )


@pytest.mark.asyncio
async def test_search_artists_wraps_generic_exception(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.search_artists.side_effect = RuntimeError("boom")

    with pytest.raises(SpotifyAPIError):
        await query_service.search_artists(
            query="query",
            limit=1,
            market=MARKET,
            include_external=True,
        )


@pytest.mark.asyncio
async def test_search_artists_raises_on_invalid_schema(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.search_artists.return_value = {"artists": None}

    with pytest.raises(SpotifyResponseError):
        await query_service.search_artists(
            query="query",
            limit=1,
            market=MARKET,
            include_external=True,
        )


@pytest.mark.asyncio
async def test_get_artist_details_includes_optional_sections(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist.return_value = {"id": ARTIST_ID, "name": "Artist"}
    query_service._safe_fetch_albums = AsyncMock(return_value={"items": [ALBUM_ID]})
    query_service._safe_fetch_top_tracks = AsyncMock(return_value={"tracks": [TRACK_ID]})
    query_service._safe_fetch_related_artists = AsyncMock(
        return_value={"artists": [OTHER_ARTIST_ID]}
    )

    details, api_calls = await query_service.get_artist_details(
        ARTIST_ID,
        include_albums=True,
        include_top_tracks=True,
        include_related_artists=True,
        market=MARKET,
        max_albums=5,
        max_tracks=3,
    )

    assert details["albums"]["items"] == [ALBUM_ID]
    assert details["top_tracks"]["tracks"] == [TRACK_ID]
    assert details["related_artists"]["artists"] == [OTHER_ARTIST_ID]
    assert api_calls == 4


@pytest.mark.asyncio
async def test_get_artist_albums_returns_metadata(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist_albums.return_value = {
        "items": [{"id": ALBUM_ID}],
        "total": 1,
        "limit": 1,
        "offset": 0,
    }

    response = await query_service.get_artist_albums(
        ARTIST_ID,
        album_type="album",
        market=MARKET,
        limit=1,
        offset=0,
    )

    assert response["total"] == 1
    assert response["items"][0]["id"] == ALBUM_ID
    assert response["metadata"]["album_type"] == "album"


@pytest.mark.asyncio
async def test_get_artist_albums_wraps_spotify_exception(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist_albums.side_effect = SpotifyRequestError("fail", status_code=500)

    with pytest.raises(SpotifyAPIError):
        await query_service.get_artist_albums(
            ARTIST_ID,
            album_type="album",
            market=MARKET,
            limit=1,
            offset=0,
        )


@pytest.mark.asyncio
async def test_get_artist_top_tracks_limits_results(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist_top_tracks.return_value = {
        "tracks": [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    }

    response = await query_service.get_artist_top_tracks(ARTIST_ID, market=MARKET, limit=2)

    assert response["tracks"] == [{"id": "1"}, {"id": "2"}]


@pytest.mark.asyncio
async def test_safe_fetch_albums_returns_error_on_exception(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_artist_albums = AsyncMock(side_effect=RuntimeError("fail"))

    response = await query_service._safe_fetch_albums(
        artist_id=ARTIST_ID, market=MARKET, limit=1
    )

    assert response["items"] == []
    assert "error" in response


@pytest.mark.asyncio
async def test_safe_fetch_albums_handles_spotify_response_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_artist_albums = AsyncMock(side_effect=SpotifyResponseError("schema"))

    response = await query_service._safe_fetch_albums(
        artist_id=ARTIST_ID, market=MARKET, limit=1
    )

    assert response["items"] == []
    assert "error" in response


@pytest.mark.asyncio
async def test_safe_fetch_top_tracks_returns_error_on_exception(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_artist_top_tracks = AsyncMock(side_effect=RuntimeError("fail"))

    response = await query_service._safe_fetch_top_tracks(
        artist_id=ARTIST_ID, market=MARKET, limit=1
    )

    assert response["tracks"] == []
    assert "error" in response


@pytest.mark.asyncio
async def test_safe_fetch_top_tracks_handles_spotify_response_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_artist_top_tracks = AsyncMock(side_effect=SpotifyResponseError("schema"))

    response = await query_service._safe_fetch_top_tracks(
        artist_id=ARTIST_ID, market=MARKET, limit=1
    )

    assert response["tracks"] == []
    assert "error" in response


@pytest.mark.asyncio
async def test_safe_fetch_related_artists_handles_spotify_api_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_related_artists = AsyncMock(side_effect=SpotifyAPIError("fail"))

    response = await query_service._safe_fetch_related_artists(ARTIST_ID)

    assert response["artists"] == []
    assert response["error_type"] == "SpotifyAPIError"


@pytest.mark.asyncio
async def test_safe_fetch_related_artists_handles_spotify_response_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_related_artists = AsyncMock(side_effect=SpotifyResponseError("schema"))

    response = await query_service._safe_fetch_related_artists(ARTIST_ID)

    assert response["artists"] == []
    assert response["error_type"] == "SpotifyAPIError"


@pytest.mark.asyncio
async def test_safe_fetch_related_artists_handles_generic_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_related_artists = AsyncMock(side_effect=RuntimeError("boom"))

    response = await query_service._safe_fetch_related_artists(ARTIST_ID)

    assert response["artists"] == []
    assert response["error_type"] == "GeneralException"


@pytest.mark.asyncio
async def test_validate_artist_for_recommendations_obscure(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist.return_value = {
        "popularity": SPOTIFY_OBSCURE_POPULARITY - 1,
        "followers": {"total": SPOTIFY_OBSCURE_FOLLOWERS - 1},
    }

    result = await query_service._validate_artist_for_recommendations(ARTIST_ID)

    assert result is not None
    assert result["count"] == 0
    assert result["metadata"]["method"] == "insufficient_data"


@pytest.mark.asyncio
async def test_validate_artist_for_recommendations_handles_exception(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist.side_effect = RuntimeError("boom")

    result = await query_service._validate_artist_for_recommendations(ARTIST_ID)

    assert result is not None
    assert "Artist not found" in result["metadata"]["error"]


@pytest.mark.asyncio
async def test_fetch_recommendations_handles_404(
    query_service: SpotifyQueryService, spotify_client: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spotify_service_query.sentry_sdk, "configure_scope", dummy_sentry_scope)
    spotify_client.get_recommendations.side_effect = SpotifyRequestError(
        "not found", status_code=404
    )

    assert await query_service._fetch_recommendations(ARTIST_ID) is None


@pytest.mark.asyncio
async def test_fetch_recommendations_handles_other_error(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_recommendations.side_effect = SpotifyRequestError(
        "fail", status_code=500
    )

    assert await query_service._fetch_recommendations(ARTIST_ID) is None


@pytest.mark.asyncio
async def test_extract_artists_from_tracks_filters_duplicates(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist.side_effect = [
        {"id": OTHER_ARTIST_ID, "name": "Other"},
        {"id": "third", "name": "Third"},
    ]

    tracks = [
        {"artists": [{"id": ARTIST_ID}]},
        {"artists": [{"id": OTHER_ARTIST_ID}]},
        {"artists": [{"id": OTHER_ARTIST_ID}]},
        {"artists": [{"id": "third"}]},
    ]

    result = await query_service._extract_artists_from_tracks(
        tracks=tracks,
        exclude_artist_id=ARTIST_ID,
    )

    assert len(result) == 2


@pytest.mark.asyncio
async def test_try_top_tracks_fallback_returns_artists(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist_top_tracks.return_value = {"tracks": [{"id": "t1"}]}
    query_service._extract_artists_from_tracks = AsyncMock(return_value=[{"id": "a1"}])

    result = await query_service._try_top_tracks_fallback(ARTIST_ID)

    assert result["count"] == 1
    assert result["metadata"]["method"] == "top_tracks_fallback"


@pytest.mark.asyncio
async def test_try_top_tracks_fallback_returns_complete_failure(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist_top_tracks.return_value = {"tracks": [{"id": "t1"}]}
    query_service._extract_artists_from_tracks = AsyncMock(return_value=[])

    result = await query_service._try_top_tracks_fallback(ARTIST_ID)

    assert result["count"] == 0
    assert result["metadata"]["method"] == "complete_failure"


@pytest.mark.asyncio
async def test_try_top_tracks_fallback_handles_exception(
    query_service: SpotifyQueryService, spotify_client: AsyncMock
) -> None:
    spotify_client.get_artist_top_tracks.side_effect = RuntimeError("boom")

    result = await query_service._try_top_tracks_fallback(ARTIST_ID)

    assert result["count"] == 0
    assert result["metadata"]["method"] == "insufficient_data"


@pytest.mark.asyncio
async def test_get_related_artists_returns_validation_result(
    query_service: SpotifyQueryService,
) -> None:
    query_service._validate_artist_for_recommendations = AsyncMock(
        return_value={"artists": [], "count": 0}
    )
    query_service._fetch_recommendations = AsyncMock()

    result = await query_service.get_related_artists(ARTIST_ID)

    assert result["count"] == 0
    query_service._fetch_recommendations.assert_not_called()


@pytest.mark.asyncio
async def test_get_related_artists_uses_fallback_when_recommendations_missing(
    query_service: SpotifyQueryService,
) -> None:
    query_service._validate_artist_for_recommendations = AsyncMock(return_value=None)
    query_service._fetch_recommendations = AsyncMock(return_value=None)
    query_service._try_top_tracks_fallback = AsyncMock(return_value={"artists": [], "count": 0})

    result = await query_service.get_related_artists(ARTIST_ID)

    assert result["count"] == 0


@pytest.mark.asyncio
async def test_get_related_artists_builds_response_from_recommendations(
    query_service: SpotifyQueryService,
) -> None:
    query_service._validate_artist_for_recommendations = AsyncMock(return_value=None)
    query_service._fetch_recommendations = AsyncMock(
        return_value={"tracks": [{"artists": [{"id": OTHER_ARTIST_ID}]}]}
    )
    query_service._extract_artists_from_tracks = AsyncMock(return_value=[{"id": OTHER_ARTIST_ID}])

    result = await query_service.get_related_artists(ARTIST_ID)

    assert result["count"] == 1
<<<<<<< Updated upstream
=======


def test_spotify_venue_suggestions_builds_structure() -> None:
    """Venue suggestion structure is now inlined in SpotifyExtractor.search_venues_by_artist."""
    from local_pulse.pipeline.enrichment.extractors.spotify_extractor import SpotifyExtractor

    extractor = MagicMock(spec=SpotifyExtractor)
    # Call the real method with a mock self
    result = SpotifyExtractor.search_venues_by_artist(extractor, "Artist", "Berlin")

    assert result["artist_name"] == "Artist"
    assert result["location"] == "Berlin"
    assert result["metadata"]["note"]
>>>>>>> Stashed changes
