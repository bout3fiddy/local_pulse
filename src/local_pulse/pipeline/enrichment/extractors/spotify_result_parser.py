"""
Spotify Result Parser - API Response Transformation

Purpose:
    Single responsibility: Transform raw Spotify API responses into
    standardized data structures. Extracted from SpotifyExtractor for SRP compliance.

Design Principles:
    - SRP: Only handles data transformation, no API calls or validation
    - Pure functions where possible for testability
    - No side effects - transformation only
"""

import logging
from datetime import datetime
from typing import Any

from local_pulse.pipeline.enrichment.constants import SPOTIFY_MIN_FOLLOWERS, SPOTIFY_MIN_POPULARITY
from local_pulse.pipeline.enrichment.utils.embed_url_generator import SpotifyEmbedGenerator

logger = logging.getLogger(__name__)


class SpotifyResultParser:
    """
    Parses and transforms raw Spotify API responses into standardized structures.

    Responsibilities:
        - Transform artist data from API format
        - Generate embed URLs for artist/track/album entities
        - Add extraction metadata and timestamps
        - Validate profile meaningfulness
    """

    @staticmethod
    def get_current_timestamp() -> str:
        """Get current timestamp in ISO format."""
        return datetime.now().isoformat()

    @staticmethod
    def process_artist_data(
        artist: dict[str, Any],
        *,
        include_external: bool = False,
    ) -> dict[str, Any]:
        """
        Process and standardize artist data from Spotify API response.

        @param artist: Raw artist data from Spotify API
        @type artist: dict[str, Any]
        @param include_external: Whether to include external URLs and detailed metadata
        @type include_external: bool
        @return: Processed artist data
        @rtype: dict[str, Any]
        """
        processed = {
            "id": artist.get("id"),
            "name": artist.get("name"),
            "popularity": artist.get("popularity"),
            "followers": artist.get("followers", {}),
            "genres": artist.get("genres", []),
            "images": artist.get("images", []),
            "uri": artist.get("uri"),
            "href": artist.get("href"),
        }

        if include_external:
            external_urls = artist.get("external_urls", {})
            spotify_web_url = external_urls.get("spotify", "")

            artist_id = artist.get("id", "")
            embed_urls = SpotifyEmbedGenerator.generate(artist_id, "artist", spotify_web_url)

            processed.update(
                {
                    "external_urls": external_urls,
                    "embed_urls": embed_urls,
                    "metadata": {
                        "total_followers": artist.get("followers", {}).get("total", 0),
                        "genre_count": len(artist.get("genres", [])),
                        "image_count": len(artist.get("images", [])),
                        "has_images": len(artist.get("images", [])) > 0,
                        "spotify_url": spotify_web_url,
                        "spotify_embed_url": embed_urls.get("spotify_embed", ""),
                        "spotify_uri": artist.get("uri", ""),
                        "extraction_timestamp": SpotifyResultParser.get_current_timestamp(),
                    },
                }
            )

        return processed

    @staticmethod
    def process_album_data(album: dict[str, Any]) -> dict[str, Any]:
        """
        Process album data from Spotify API response.

        @param album: Raw album data from Spotify API
        @type album: dict[str, Any]
        @return: Processed album data
        @rtype: dict[str, Any]
        """
        album_id = album.get("id")
        album_external_urls = album.get("external_urls", {})
        album_web_url = album_external_urls.get("spotify", "")

        album_embed_urls = SpotifyEmbedGenerator.generate(album_id, "album", album_web_url)

        return {
            "id": album_id,
            "name": album.get("name"),
            "album_type": album.get("album_type"),
            "release_date": album.get("release_date"),
            "release_date_precision": album.get("release_date_precision"),
            "total_tracks": album.get("total_tracks"),
            "images": album.get("images", []),
            "external_urls": album_external_urls,
            "embed_urls": album_embed_urls,
            "markets": album.get("available_markets", []),
            "uri": album.get("uri"),
        }

    @staticmethod
    def process_track_data(track: dict[str, Any]) -> dict[str, Any]:
        """
        Process track data from Spotify API response.

        @param track: Raw track data from Spotify API
        @type track: dict[str, Any]
        @return: Processed track data
        @rtype: dict[str, Any]
        """
        track_id = track.get("id")
        track_external_urls = SpotifyResultParser._external_urls(track)
        track_web_url = SpotifyResultParser._spotify_url(track_external_urls)
        track_embed_urls = SpotifyResultParser._embed_urls(track_id, "track", track_web_url)

        album_data = SpotifyResultParser._album_data(track)
        album_payload = SpotifyResultParser._album_payload(album_data)

        return {
            "id": track_id,
            "name": track.get("name"),
            "popularity": track.get("popularity"),
            "duration_ms": track.get("duration_ms"),
            "explicit": track.get("explicit"),
            "preview_url": track.get("preview_url"),
            "track_number": track.get("track_number"),
            "external_urls": track_external_urls,
            "embed_urls": track_embed_urls,
            "album": album_payload,
            "uri": track.get("uri"),
        }

    @staticmethod
    def is_profile_valid(spotify_data: dict[str, Any] | None) -> bool:
        """
        Check if Spotify profile has meaningful content.

        A profile is considered valid if it has:
        - At least one top track, OR
        - At least one album, OR
        - At least 10 followers AND popularity >= 5

        @param spotify_data: Spotify artist data dictionary
        @type spotify_data: dict[str, Any] | None
        @return: True if profile has meaningful content
        @rtype: bool
        """
        if not spotify_data:
            return False

        if SpotifyResultParser._has_entries(
            spotify_data.get("top_tracks", []),
            nested_list_key="tracks",
        ):
            return True

        if SpotifyResultParser._has_entries(
            spotify_data.get("albums", []),
            nested_list_key="items",
        ):
            return True

        followers = SpotifyResultParser._followers_total(spotify_data.get("followers", 0))
        popularity = SpotifyResultParser._numeric_value(spotify_data.get("popularity", 0))

        return bool(followers >= SPOTIFY_MIN_FOLLOWERS and popularity >= SPOTIFY_MIN_POPULARITY)

    @staticmethod
    def _external_urls(payload: dict[str, Any]) -> dict[str, Any]:
        external_urls = payload.get("external_urls", {})
        return external_urls if isinstance(external_urls, dict) else {}

    @staticmethod
    def _spotify_url(external_urls: dict[str, Any]) -> str:
        spotify_url = external_urls.get("spotify", "")
        return spotify_url if isinstance(spotify_url, str) else ""

    @staticmethod
    def _album_data(track: dict[str, Any]) -> dict[str, Any]:
        album = track.get("album", {})
        return album if isinstance(album, dict) else {}

    @staticmethod
    def _embed_urls(resource_id: Any, resource_type: str, web_url: str) -> dict[str, str]:
        return SpotifyEmbedGenerator.generate(resource_id, resource_type, web_url)

    @staticmethod
    def _album_payload(album_data: dict[str, Any]) -> dict[str, Any]:
        if not album_data:
            return {}

        album_external_urls = SpotifyResultParser._external_urls(album_data)
        album_web_url = SpotifyResultParser._spotify_url(album_external_urls)
        album_embed_urls = SpotifyResultParser._embed_urls(
            album_data.get("id", ""),
            "album",
            album_web_url,
        )
        return {
            "id": album_data.get("id"),
            "name": album_data.get("name"),
            "release_date": album_data.get("release_date"),
            "external_urls": album_external_urls,
            "embed_urls": album_embed_urls,
        }

    @staticmethod
    def _has_entries(value: Any, *, nested_list_key: str) -> bool:
        if isinstance(value, list):
            return len(value) > 0
        if isinstance(value, dict):
            nested = value.get(nested_list_key, [])
            return isinstance(nested, list) and len(nested) > 0
        return False

    @staticmethod
    def _followers_total(value: Any) -> int:
        if isinstance(value, dict):
            return SpotifyResultParser._numeric_value(value.get("total", 0))
        return SpotifyResultParser._numeric_value(value)

    @staticmethod
    def _numeric_value(value: Any) -> int:
        if isinstance(value, bool):
            return 0
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        return 0
