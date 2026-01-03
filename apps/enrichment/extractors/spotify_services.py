"""Spotify client services for API calls and profile evaluation."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import sentry_sdk
import spotipy
from spotipy.exceptions import SpotifyException

from apps.enrichment.extractors.spotify_errors import SpotifyAPIError
from apps.enrichment.extractors.spotify_result_parser import SpotifyResultParser
from apps.shared.constants import (
    HTTP_NOT_FOUND,
    SPOTIFY_DEFAULT_MARKET,
    SPOTIFY_MAX_RELATED_ARTISTS,
    SPOTIFY_OBSCURE_FOLLOWERS,
    SPOTIFY_OBSCURE_POPULARITY,
    SPOTIFY_RECOMMENDATIONS_LIMIT,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SpotifyClient:
    """Thin wrapper around spotipy client calls."""

    client: spotipy.Spotify

    def search_artists(self, *, query: str, limit: int, market: str) -> dict[str, Any]:
        return self.client.search(q=query, type="artist", limit=limit, market=market)

    def get_artist(self, artist_id: str) -> dict[str, Any]:
        return self.client.artist(artist_id)

    def get_artist_albums(
        self,
        *,
        artist_id: str,
        album_type: str,
        market: str,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        return self.client.artist_albums(
            artist_id=artist_id,
            album_type=album_type,
            country=market,
            limit=limit,
            offset=offset,
        )

    def get_artist_top_tracks(self, *, artist_id: str, market: str) -> dict[str, Any]:
        return self.client.artist_top_tracks(artist_id=artist_id, country=market)

    def get_recommendations(self, *, artist_id: str, limit: int) -> dict[str, Any]:
        return self.client.recommendations(seed_artists=[artist_id], limit=limit)


@dataclass(frozen=True)
class SpotifyProfileScorer:
    """Evaluate whether a Spotify profile is meaningful."""

    parser: SpotifyResultParser

    def is_valid(self, spotify_data: dict[str, Any] | None) -> bool:
        return self.parser.is_profile_valid(spotify_data)


@dataclass
class SpotifyQueryService:
    """Query Spotify API and transform responses."""

    client: SpotifyClient
    parser: SpotifyResultParser

    def search_artists(
        self,
        *,
        query: str,
        limit: int,
        market: str,
        include_external: bool,
    ) -> list[dict[str, Any]]:
        try:
            results = self.client.search_artists(query=query, limit=limit, market=market)
            artists = results.get("artists", {}).get("items", [])
            return [
                self.parser.process_artist_data(artist, include_external=include_external)
                for artist in artists
            ]
        except SpotifyException as exc:
            logger.error("Spotify API search failed: %s", exc)
            raise SpotifyAPIError(f"Failed to search artists: {exc}") from exc
        except Exception as exc:
            logger.exception("Unexpected error during artist search: %s", exc)
            raise SpotifyAPIError(f"Unexpected error during artist search: {exc}") from exc

    def get_artist_details(
        self,
        artist_id: str,
        *,
        include_albums: bool,
        include_top_tracks: bool,
        include_related_artists: bool,
        market: str,
        max_albums: int,
        max_tracks: int,
    ) -> tuple[dict[str, Any], int]:
        try:
            api_calls = 0
            artist = self.client.get_artist(artist_id)
            api_calls += 1

            artist_details = self.parser.process_artist_data(artist, include_external=True)
            artist_details["extraction_metadata"] = self._build_metadata(
                market=market,
                include_albums=include_albums,
                include_top_tracks=include_top_tracks,
                include_related_artists=include_related_artists,
                max_albums=max_albums,
                max_tracks=max_tracks,
            )

            api_calls += self._append_optional_sections(
                artist_details=artist_details,
                artist_id=artist_id,
                include_albums=include_albums,
                include_top_tracks=include_top_tracks,
                include_related_artists=include_related_artists,
                market=market,
                max_albums=max_albums,
                max_tracks=max_tracks,
            )

            return artist_details, api_calls
        except SpotifyException as exc:
            logger.error("Spotify API artist details failed: %s", exc)
            raise SpotifyAPIError(f"Failed to get artist details: {exc}") from exc
        except Exception as exc:
            logger.exception("Unexpected error during artist details extraction: %s", exc)
            raise SpotifyAPIError(
                f"Unexpected error during artist details extraction: {exc}"
            ) from exc

    def get_artist_albums(
        self,
        artist_id: str,
        *,
        album_type: str,
        market: str,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        try:
            albums_response = self.client.get_artist_albums(
                artist_id=artist_id,
                album_type=album_type,
                market=market,
                limit=limit,
                offset=offset,
            )
            albums = [
                self.parser.process_album_data(album) for album in albums_response.get("items", [])
            ]

            return {
                "total": albums_response.get("total", 0),
                "limit": albums_response.get("limit", limit),
                "offset": albums_response.get("offset", offset),
                "items": albums,
                "metadata": {
                    "album_type": album_type,
                    "market": market,
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                },
            }
        except SpotifyException as exc:
            raise SpotifyAPIError(f"Failed to get artist albums: {exc}") from exc

    def get_artist_top_tracks(
        self,
        artist_id: str,
        *,
        market: str,
        limit: int,
    ) -> dict[str, Any]:
        try:
            top_tracks_response = self.client.get_artist_top_tracks(
                artist_id=artist_id, market=market
            )
            tracks = [
                self.parser.process_track_data(track)
                for track in top_tracks_response.get("tracks", [])[:limit]
            ]
            return {
                "tracks": tracks,
                "market": market,
                "metadata": {
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                    "tracks_count": len(tracks),
                },
            }
        except SpotifyException as exc:
            raise SpotifyAPIError(f"Failed to get top tracks: {exc}") from exc

    def get_related_artists(self, artist_id: str) -> dict[str, Any]:
        try:
            validation = self._validate_artist_for_recommendations(artist_id)
            if validation is not None:
                return validation

            recommendations = self._fetch_recommendations(artist_id)
            if recommendations is None:
                return self._try_top_tracks_fallback(artist_id)

            related_artists = self._extract_artists_from_tracks(
                tracks=recommendations.get("tracks", []),
                exclude_artist_id=artist_id,
            )

            return {
                "artists": related_artists,
                "count": len(related_artists),
                "metadata": {"extraction_timestamp": self.parser.get_current_timestamp()},
            }
        except SpotifyException as exc:
            raise SpotifyAPIError(f"Failed to get related artists: {exc}") from exc

    def _build_metadata(
        self,
        *,
        market: str,
        include_albums: bool,
        include_top_tracks: bool,
        include_related_artists: bool,
        max_albums: int,
        max_tracks: int,
    ) -> dict[str, Any]:
        return {
            "timestamp": self.parser.get_current_timestamp(),
            "market": market,
            "include_albums": include_albums,
            "include_top_tracks": include_top_tracks,
            "include_related_artists": include_related_artists,
            "max_albums": max_albums,
            "max_tracks": max_tracks,
        }

    def _append_optional_sections(
        self,
        *,
        artist_details: dict[str, Any],
        artist_id: str,
        include_albums: bool,
        include_top_tracks: bool,
        include_related_artists: bool,
        market: str,
        max_albums: int,
        max_tracks: int,
    ) -> int:
        api_calls = 0

        if include_albums:
            api_calls += 1
            artist_details["albums"] = self._safe_fetch_albums(
                artist_id=artist_id,
                market=market,
                limit=max_albums,
            )

        if include_top_tracks:
            api_calls += 1
            artist_details["top_tracks"] = self._safe_fetch_top_tracks(
                artist_id=artist_id,
                market=market,
                limit=max_tracks,
            )

        if include_related_artists:
            api_calls += 1
            artist_details["related_artists"] = self._safe_fetch_related_artists(artist_id)

        return api_calls

    def _safe_fetch_albums(self, *, artist_id: str, market: str, limit: int) -> dict[str, Any]:
        try:
            return self.get_artist_albums(
                artist_id,
                album_type="album,single,appears_on,compilation",
                market=market,
                limit=limit,
                offset=0,
            )
        except Exception as exc:
            # Safe fallback: album data is optional for artist detail response.
            logger.warning("Failed to fetch albums for artist %s: %s", artist_id, exc)
            return {"error": str(exc), "items": []}

    def _safe_fetch_top_tracks(self, *, artist_id: str, market: str, limit: int) -> dict[str, Any]:
        try:
            return self.get_artist_top_tracks(artist_id, market=market, limit=limit)
        except Exception as exc:
            # Safe fallback: top tracks are optional for artist detail response.
            logger.warning("Failed to fetch top tracks for artist %s: %s", artist_id, exc)
            return {"error": str(exc), "tracks": []}

    def _safe_fetch_related_artists(self, artist_id: str) -> dict[str, Any]:
        try:
            return self.get_related_artists(artist_id)
        except SpotifyAPIError as exc:
            # Safe fallback: related artists are optional enrichment.
            logger.warning("Failed to fetch related artists for artist %s: %s", artist_id, exc)
            return {
                "error": str(exc),
                "artists": [],
                "error_type": "SpotifyAPIError",
            }
        except Exception as exc:
            # Safe fallback: related artists are optional enrichment.
            logger.warning("Failed to fetch related artists for artist %s: %s", artist_id, exc)
            return {
                "error": str(exc),
                "artists": [],
                "error_type": "GeneralException",
            }

    def _validate_artist_for_recommendations(self, artist_id: str) -> dict[str, Any] | None:
        try:
            artist_info = self.client.get_artist(artist_id)
            popularity = artist_info.get("popularity", 0)
            followers = artist_info.get("followers", {}).get("total", 0)

            if followers < SPOTIFY_OBSCURE_FOLLOWERS or popularity < SPOTIFY_OBSCURE_POPULARITY:
                logger.info(
                    "Artist %s too obscure for recommendations (popularity: %s, followers: %s)",
                    artist_id,
                    popularity,
                    followers,
                )
                return {
                    "artists": [],
                    "count": 0,
                    "metadata": {
                        "extraction_timestamp": self.parser.get_current_timestamp(),
                        "error": "Artist too obscure for recommendations",
                        "popularity": popularity,
                        "followers": followers,
                        "method": "insufficient_data",
                    },
                }
            return None
        except Exception as exc:
            logger.warning("Artist %s not found or not accessible: %s", artist_id, exc)
            return {
                "artists": [],
                "count": 0,
                "metadata": {
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                    "error": f"Artist not found: {exc}",
                },
            }

    def _fetch_recommendations(self, artist_id: str) -> dict[str, Any] | None:
        try:
            return self.client.get_recommendations(
                artist_id=artist_id,
                limit=SPOTIFY_RECOMMENDATIONS_LIMIT,
            )
        except SpotifyException as exc:
            http_status = getattr(exc, "http_status", None)
            if http_status == HTTP_NOT_FOUND:
                with sentry_sdk.configure_scope() as scope:
                    scope.set_tag("spotify_404_expected", "true")
                    scope.level = "info"
                logger.info(
                    "Recommendations API returned 404 for artist %s: %s",
                    artist_id,
                    exc,
                )
            else:
                logger.info("Recommendations API failed for artist %s: %s", artist_id, exc)
            return None
        except Exception as exc:
            logger.info("Recommendations API failed for artist %s: %s", artist_id, exc)
            return None

    def _extract_artists_from_tracks(
        self,
        *,
        tracks: Sequence[dict[str, Any]],
        exclude_artist_id: str,
    ) -> list[dict[str, Any]]:
        seen_artists: set[str] = set()
        related_artists: list[dict[str, Any]] = []

        for track in tracks:
            track_artist = track.get("artists", [{}])[0]
            artist_id_from_track = track_artist.get("id")

            if not artist_id_from_track or artist_id_from_track == exclude_artist_id:
                continue
            if artist_id_from_track in seen_artists:
                continue

            seen_artists.add(artist_id_from_track)
            try:
                artist_details = self.client.get_artist(artist_id_from_track)
                related_artists.append(self.parser.process_artist_data(artist_details))
                if len(related_artists) >= SPOTIFY_MAX_RELATED_ARTISTS:
                    break
            except Exception as exc:
                logger.debug("Failed to get details for artist %s: %s", artist_id_from_track, exc)
                continue

        return related_artists

    def _try_top_tracks_fallback(self, artist_id: str) -> dict[str, Any]:
        try:
            top_tracks = self.client.get_artist_top_tracks(
                artist_id=artist_id,
                market=SPOTIFY_DEFAULT_MARKET,
            )
            tracks = top_tracks.get("tracks", [])[:SPOTIFY_RECOMMENDATIONS_LIMIT]
            related_artists = self._extract_artists_from_tracks(
                tracks=tracks,
                exclude_artist_id=artist_id,
            )

            if related_artists:
                return {
                    "artists": related_artists,
                    "count": len(related_artists),
                    "metadata": {
                        "extraction_timestamp": self.parser.get_current_timestamp(),
                        "method": "top_tracks_fallback",
                        "note": "Used top tracks fallback due to recommendations API failure",
                    },
                }

            logger.info("Both recommendations and top tracks failed for artist %s", artist_id)
            return {
                "artists": [],
                "count": 0,
                "metadata": {
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                    "error": "Both recommendations and top tracks failed",
                    "method": "complete_failure",
                    "note": "Artist may be too new or have insufficient data",
                },
            }
        except Exception as exc:
            logger.info(
                "Artist %s lacks sufficient data for recommendations: %s",
                artist_id,
                exc,
            )
            return {
                "artists": [],
                "count": 0,
                "metadata": {
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                    "error": f"Artist lacks sufficient data: {exc}",
                    "method": "insufficient_data",
                    "note": "Some artists don't have enough data for Spotify recommendations",
                },
            }


@dataclass(frozen=True)
class SpotifyVenueSuggestions:
    """Provide external venue API suggestions for artists."""

    parser: SpotifyResultParser

    def build(self, artist_name: str, location: str | None) -> dict[str, Any]:
        return {
            "artist_name": artist_name,
            "location": location,
            "venue_data": [],
            "integration_suggestions": {
                "apis_to_consider": [
                    {
                        "name": "Songkick API",
                        "description": "Concert and venue information",
                        "url": "https://www.songkick.com/developer",
                    },
                    {
                        "name": "Bandsintown API",
                        "description": "Artist events and venue data",
                        "url": "https://app.bandsintown.com/api/overview",
                    },
                    {
                        "name": "Ticketmaster Discovery API",
                        "description": "Events and venue information",
                        "url": "https://developer.ticketmaster.com/products-and-docs/apis/discovery-api/v2/",
                    },
                    {
                        "name": "Last.fm API",
                        "description": "Artist events and venue data",
                        "url": "https://www.last.fm/api",
                    },
                ],
                "integration_approach": [
                    "1. Use Spotify to get comprehensive artist information",
                    "2. Cross-reference artist data with venue APIs using artist name/ID",
                    "3. Combine Spotify metadata with venue/concert information",
                    "4. Enrich with location data from Google Places API",
                ],
            },
            "metadata": {
                "timestamp": self.parser.get_current_timestamp(),
                "note": "Spotify API does not provide venue information directly",
            },
        }
