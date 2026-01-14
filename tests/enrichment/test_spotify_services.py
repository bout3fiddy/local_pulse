"""Tests for Spotify service utilities."""

from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest

from apps.pipeline.enrichment.extractors import spotify_services
from apps.pipeline.enrichment.extractors.spotify_errors import SpotifyAPIError, SpotifyResponseError
from apps.pipeline.enrichment.extractors.spotify_services import (
    SpotifyClient,
    SpotifyProfileScorer,
    SpotifyQueryService,
    SpotifyVenueSuggestions,
)
from apps.shared.constants import (
    SPOTIFY_OBSCURE_FOLLOWERS,
    SPOTIFY_OBSCURE_POPULARITY,
)

ARTIST_ID = "artist-123"
OTHER_ARTIST_ID = "artist-456"
TRACK_ID = "track-123"
ALBUM_ID = "album-123"
MARKET = "US"


class FakeSpotifyException(Exception):
    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status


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
def spotify_client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def query_service(spotify_client: MagicMock, parser: MagicMock) -> SpotifyQueryService:
    return SpotifyQueryService(client=spotify_client, parser=parser)


def test_profile_scorer_delegates_to_parser(parser: MagicMock) -> None:
    scorer = SpotifyProfileScorer(parser=parser)
    assert scorer.is_valid({"id": ARTIST_ID}) is True
    parser.is_profile_valid.assert_called_once()


def test_spotify_client_wraps_spotipy_client_calls() -> None:
    spotipy_client = MagicMock()
    client = SpotifyClient(client=spotipy_client)

    client.search_artists(query="query", limit=1, market=MARKET)
    client.get_artist(ARTIST_ID)
    client.get_artist_albums(
        artist_id=ARTIST_ID,
        album_type="album",
        market=MARKET,
        limit=1,
        offset=0,
    )
    client.get_artist_top_tracks(artist_id=ARTIST_ID, market=MARKET)
    client.get_recommendations(artist_id=ARTIST_ID, limit=1)

    spotipy_client.search.assert_called_once_with(
        q="query",
        type="artist",
        limit=1,
        market=MARKET,
    )
    spotipy_client.artist.assert_called_once_with(ARTIST_ID)
    spotipy_client.artist_albums.assert_called_once_with(
        artist_id=ARTIST_ID,
        album_type="album",
        country=MARKET,
        limit=1,
        offset=0,
    )
    spotipy_client.artist_top_tracks.assert_called_once_with(
        artist_id=ARTIST_ID,
        country=MARKET,
    )
    spotipy_client.recommendations.assert_called_once_with(
        seed_artists=[ARTIST_ID],
        limit=1,
    )


def test_search_artists_processes_results(
    query_service: SpotifyQueryService, spotify_client: MagicMock, parser: MagicMock
) -> None:
    spotify_client.search_artists.return_value = {
        "artists": {"items": [{"id": ARTIST_ID}, {"id": OTHER_ARTIST_ID}]}
    }

    results = query_service.search_artists(
        query="query",
        limit=2,
        market=MARKET,
        include_external=False,
    )

    assert len(results) == 2
    assert parser.process_artist_data.call_count == 2
    first_call_artist = parser.process_artist_data.call_args_list[0][0][0]
    assert first_call_artist["id"] == ARTIST_ID


def test_search_artists_wraps_spotify_exception(
    query_service: SpotifyQueryService, spotify_client: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spotify_services, "SpotifyException", FakeSpotifyException)
    spotify_client.search_artists.side_effect = FakeSpotifyException("fail")

    with pytest.raises(SpotifyAPIError):
        query_service.search_artists(
            query="query",
            limit=1,
            market=MARKET,
            include_external=True,
        )


def test_search_artists_wraps_generic_exception(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.search_artists.side_effect = RuntimeError("boom")

    with pytest.raises(SpotifyAPIError):
        query_service.search_artists(
            query="query",
            limit=1,
            market=MARKET,
            include_external=True,
        )


def test_search_artists_raises_on_invalid_schema(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.search_artists.return_value = {"artists": None}

    with pytest.raises(SpotifyResponseError):
        query_service.search_artists(
            query="query",
            limit=1,
            market=MARKET,
            include_external=True,
        )


def test_get_artist_details_includes_optional_sections(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist.return_value = {"id": ARTIST_ID, "name": "Artist"}
    query_service._safe_fetch_albums = MagicMock(return_value={"items": [ALBUM_ID]})
    query_service._safe_fetch_top_tracks = MagicMock(return_value={"tracks": [TRACK_ID]})
    query_service._safe_fetch_related_artists = MagicMock(
        return_value={"artists": [OTHER_ARTIST_ID]}
    )

    details, api_calls = query_service.get_artist_details(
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


def test_get_artist_albums_returns_metadata(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist_albums.return_value = {
        "items": [{"id": ALBUM_ID}],
        "total": 1,
        "limit": 1,
        "offset": 0,
    }

    response = query_service.get_artist_albums(
        ARTIST_ID,
        album_type="album",
        market=MARKET,
        limit=1,
        offset=0,
    )

    assert response["total"] == 1
    assert response["items"][0]["id"] == ALBUM_ID
    assert response["metadata"]["album_type"] == "album"


def test_get_artist_albums_wraps_spotify_exception(
    query_service: SpotifyQueryService, spotify_client: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spotify_services, "SpotifyException", FakeSpotifyException)
    spotify_client.get_artist_albums.side_effect = FakeSpotifyException("fail")

    with pytest.raises(SpotifyAPIError):
        query_service.get_artist_albums(
            ARTIST_ID,
            album_type="album",
            market=MARKET,
            limit=1,
            offset=0,
        )


def test_get_artist_top_tracks_limits_results(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist_top_tracks.return_value = {
        "tracks": [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    }

    response = query_service.get_artist_top_tracks(ARTIST_ID, market=MARKET, limit=2)

    assert response["tracks"] == [{"id": "1"}, {"id": "2"}]


def test_safe_fetch_albums_returns_error_on_exception(query_service: SpotifyQueryService) -> None:
    query_service.get_artist_albums = MagicMock(side_effect=RuntimeError("fail"))

    response = query_service._safe_fetch_albums(artist_id=ARTIST_ID, market=MARKET, limit=1)

    assert response["items"] == []
    assert "error" in response


def test_safe_fetch_albums_handles_spotify_response_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_artist_albums = MagicMock(side_effect=SpotifyResponseError("schema"))

    response = query_service._safe_fetch_albums(artist_id=ARTIST_ID, market=MARKET, limit=1)

    assert response["items"] == []
    assert "error" in response


def test_safe_fetch_top_tracks_returns_error_on_exception(query_service: SpotifyQueryService) -> None:
    query_service.get_artist_top_tracks = MagicMock(side_effect=RuntimeError("fail"))

    response = query_service._safe_fetch_top_tracks(artist_id=ARTIST_ID, market=MARKET, limit=1)

    assert response["tracks"] == []
    assert "error" in response


def test_safe_fetch_top_tracks_handles_spotify_response_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_artist_top_tracks = MagicMock(side_effect=SpotifyResponseError("schema"))

    response = query_service._safe_fetch_top_tracks(artist_id=ARTIST_ID, market=MARKET, limit=1)

    assert response["tracks"] == []
    assert "error" in response


def test_safe_fetch_related_artists_handles_spotify_api_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_related_artists = MagicMock(side_effect=SpotifyAPIError("fail"))

    response = query_service._safe_fetch_related_artists(ARTIST_ID)

    assert response["artists"] == []
    assert response["error_type"] == "SpotifyAPIError"


def test_safe_fetch_related_artists_handles_spotify_response_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_related_artists = MagicMock(side_effect=SpotifyResponseError("schema"))

    response = query_service._safe_fetch_related_artists(ARTIST_ID)

    assert response["artists"] == []
    assert response["error_type"] == "SpotifyAPIError"


def test_safe_fetch_related_artists_handles_generic_error(
    query_service: SpotifyQueryService,
) -> None:
    query_service.get_related_artists = MagicMock(side_effect=RuntimeError("boom"))

    response = query_service._safe_fetch_related_artists(ARTIST_ID)

    assert response["artists"] == []
    assert response["error_type"] == "GeneralException"


def test_validate_artist_for_recommendations_obscure(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist.return_value = {
        "popularity": SPOTIFY_OBSCURE_POPULARITY - 1,
        "followers": {"total": SPOTIFY_OBSCURE_FOLLOWERS - 1},
    }

    result = query_service._validate_artist_for_recommendations(ARTIST_ID)

    assert result is not None
    assert result["count"] == 0
    assert result["metadata"]["method"] == "insufficient_data"


def test_validate_artist_for_recommendations_handles_exception(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist.side_effect = RuntimeError("boom")

    result = query_service._validate_artist_for_recommendations(ARTIST_ID)

    assert result is not None
    assert "Artist not found" in result["metadata"]["error"]


def test_fetch_recommendations_handles_404(
    query_service: SpotifyQueryService, spotify_client: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spotify_services, "SpotifyException", FakeSpotifyException)
    monkeypatch.setattr(spotify_services.sentry_sdk, "configure_scope", dummy_sentry_scope)
    spotify_client.get_recommendations.side_effect = FakeSpotifyException("not found", 404)

    assert query_service._fetch_recommendations(ARTIST_ID) is None


def test_fetch_recommendations_handles_other_error(
    query_service: SpotifyQueryService, spotify_client: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spotify_services, "SpotifyException", FakeSpotifyException)
    spotify_client.get_recommendations.side_effect = FakeSpotifyException("fail", 500)

    assert query_service._fetch_recommendations(ARTIST_ID) is None


def test_extract_artists_from_tracks_filters_duplicates(
    query_service: SpotifyQueryService, spotify_client: MagicMock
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

    result = query_service._extract_artists_from_tracks(
        tracks=tracks,
        exclude_artist_id=ARTIST_ID,
    )

    assert len(result) == 2


def test_try_top_tracks_fallback_returns_artists(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist_top_tracks.return_value = {"tracks": [{"id": "t1"}]}
    query_service._extract_artists_from_tracks = MagicMock(return_value=[{"id": "a1"}])

    result = query_service._try_top_tracks_fallback(ARTIST_ID)

    assert result["count"] == 1
    assert result["metadata"]["method"] == "top_tracks_fallback"


def test_try_top_tracks_fallback_returns_complete_failure(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist_top_tracks.return_value = {"tracks": [{"id": "t1"}]}
    query_service._extract_artists_from_tracks = MagicMock(return_value=[])

    result = query_service._try_top_tracks_fallback(ARTIST_ID)

    assert result["count"] == 0
    assert result["metadata"]["method"] == "complete_failure"


def test_try_top_tracks_fallback_handles_exception(
    query_service: SpotifyQueryService, spotify_client: MagicMock
) -> None:
    spotify_client.get_artist_top_tracks.side_effect = RuntimeError("boom")

    result = query_service._try_top_tracks_fallback(ARTIST_ID)

    assert result["count"] == 0
    assert result["metadata"]["method"] == "insufficient_data"


def test_get_related_artists_returns_validation_result(
    query_service: SpotifyQueryService,
) -> None:
    query_service._validate_artist_for_recommendations = MagicMock(
        return_value={"artists": [], "count": 0}
    )
    query_service._fetch_recommendations = MagicMock()

    result = query_service.get_related_artists(ARTIST_ID)

    assert result["count"] == 0
    query_service._fetch_recommendations.assert_not_called()


def test_get_related_artists_uses_fallback_when_recommendations_missing(
    query_service: SpotifyQueryService,
) -> None:
    query_service._validate_artist_for_recommendations = MagicMock(return_value=None)
    query_service._fetch_recommendations = MagicMock(return_value=None)
    query_service._try_top_tracks_fallback = MagicMock(return_value={"artists": [], "count": 0})

    result = query_service.get_related_artists(ARTIST_ID)

    assert result["count"] == 0


def test_get_related_artists_builds_response_from_recommendations(
    query_service: SpotifyQueryService,
) -> None:
    query_service._validate_artist_for_recommendations = MagicMock(return_value=None)
    query_service._fetch_recommendations = MagicMock(
        return_value={"tracks": [{"artists": [{"id": OTHER_ARTIST_ID}]}]}
    )
    query_service._extract_artists_from_tracks = MagicMock(return_value=[{"id": OTHER_ARTIST_ID}])

    result = query_service.get_related_artists(ARTIST_ID)

    assert result["count"] == 1


def test_spotify_venue_suggestions_builds_structure(parser: MagicMock) -> None:
    suggestions = SpotifyVenueSuggestions(parser=parser)

    result = suggestions.build("Artist", "Berlin")

    assert result["artist_name"] == "Artist"
    assert result["location"] == "Berlin"
    assert result["metadata"]["note"]
