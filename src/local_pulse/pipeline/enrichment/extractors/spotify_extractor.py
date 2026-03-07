"""Spotify API extractor facade for enrichment workflows."""

import logging
from typing import Any

from local_pulse.integrations.extractors.base import BaseAPIExtractor, TrackedOperationSpec
from local_pulse.pipeline.enrichment.constants import (
    SPOTIFY_API_TIMEOUT_SECONDS,
    SPOTIFY_DEFAULT_MARKET,
    SPOTIFY_DEFAULT_SEARCH_LIMIT,
    SPOTIFY_MAX_RETRIES,
    SPOTIFY_MAX_SEARCH_LIMIT,
)
from local_pulse.pipeline.enrichment.extractors.spotify_errors import (
    SpotifyAPIError,
    SpotifyConfigurationError,
    SpotifyRequestError,
)
from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser
from local_pulse.pipeline.enrichment.extractors.spotify_service_client import SpotifyClient
from local_pulse.pipeline.enrichment.extractors.spotify_service_query import SpotifyQueryService
from local_pulse.pipeline.enrichment.extractors.spotify_token_manager import SpotifyTokenManager
from local_pulse.pipeline.metrics.cost_calculator_core import APIProvider
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

SPOTIFY_SEARCH_OPERATION = TrackedOperationSpec(operation="search", api_calls=1)
SPOTIFY_ARTIST_DETAILS_OPERATION = TrackedOperationSpec(operation="artist_details", api_calls=0)
SPOTIFY_ARTISTS_BATCH_OPERATION = TrackedOperationSpec(operation="artists_batch", api_calls=1)


class SpotifyExtractor(BaseAPIExtractor):
    """Facade for Spotify API operations and enrichment helpers."""

    _parser: SpotifyResultParser = SpotifyResultParser()

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        timeout: float = SPOTIFY_API_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(provider=APIProvider.SPOTIFY, timeout=timeout)

        self.client_id = client_id or settings.spotify_client_id
        self.client_secret = client_secret or settings.spotify_client_secret
        self._validate_config()

        token_manager = SpotifyTokenManager(
            client_id=self.client_id,
            client_secret=self.client_secret,
            timeout=int(timeout),
        )
        self._parser = SpotifyResultParser()
        self._query_service = SpotifyQueryService(
            SpotifyClient(
                token_manager=token_manager,
                api_base_url=settings.spotify_api_base_url,
                timeout=timeout,
            ),
            self._parser,
        )
        logger.info("Spotify extractor initialized")

    def _validate_config(self) -> None:
        if not self.client_id:
            raise SpotifyConfigurationError(
                "Spotify Client ID is required. Set SPOTIFY_CLIENT_ID environment variable "
                "or pass client_id parameter."
            )
        if not self.client_secret:
            raise SpotifyConfigurationError(
                "Spotify Client Secret is required. Set SPOTIFY_CLIENT_SECRET environment variable "
                "or pass client_secret parameter."
            )

    async def search_artists(
        self,
        query: str,
        limit: int = SPOTIFY_DEFAULT_SEARCH_LIMIT,
        market: str = SPOTIFY_DEFAULT_MARKET,
        *,
        include_external: bool = False,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> list[dict[str, Any]]:
        if not query or not query.strip():
            raise SpotifyAPIError("Search query cannot be empty")
        if not (1 <= limit <= SPOTIFY_MAX_SEARCH_LIMIT):
            raise SpotifyAPIError("Search limit must be between 1 and 50")

        logger.info(
            "Searching Spotify artists",
            extra={"query": query, "limit": limit, "market": market},
        )

        async def _operation() -> list[dict[str, Any]]:
            return await self._query_service.search_artists(
                query=query,
                limit=limit,
                market=market,
                include_external=include_external,
            )

        def _metadata(artists_result: list[dict[str, Any]]) -> dict[str, Any]:
            return {
                "query": query[:100],
                "limit": limit,
                "market": market,
                "results_count": len(artists_result),
            }

        artists, response_time = await self._run_tracked_operation(
            spec=SPOTIFY_SEARCH_OPERATION,
            cost_calculator=self.cost_tracker.calculate_spotify_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            metadata_factory=_metadata,
        )

        logger.info(
            "Spotify artist search completed",
            extra={
                "query": query,
                "results_count": len(artists),
                "response_time_ms": int(response_time * 1000),
            },
        )

        return artists

    async def get_artist_details(
        self,
        artist_id: str,
        *,
        artist_payload: dict[str, Any] | None = None,
        include_albums: bool = True,
        include_top_tracks: bool = True,
        include_related_artists: bool = True,
        market: str = SPOTIFY_DEFAULT_MARKET,
        max_albums: int = 3,
        max_tracks: int = 32,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> dict[str, Any]:
        if not artist_id or not artist_id.strip():
            raise SpotifyAPIError("Artist ID cannot be empty")

        logger.info(
            "Fetching detailed artist information",
            extra={
                "artist_id": artist_id,
                "include_albums": include_albums,
                "include_top_tracks": include_top_tracks,
                "include_related_artists": include_related_artists,
                "max_albums": max_albums,
                "max_tracks": max_tracks,
            },
        )

        async def _operation() -> tuple[dict[str, Any], int]:
            return await self._query_service.get_artist_details(
                artist_id,
                artist_payload=artist_payload,
                include_albums=include_albums,
                include_top_tracks=include_top_tracks,
                include_related_artists=include_related_artists,
                market=market,
                max_albums=max_albums,
                max_tracks=max_tracks,
            )

        def _metadata(details_result: tuple[dict[str, Any], int]) -> dict[str, Any]:
            artist_details_result, _api_calls = details_result
            return {
                "artist_id": artist_id,
                "market": market,
                "artist_name": artist_details_result.get("name", "unknown"),
            }

        details_result, response_time = await self._run_tracked_operation(
            spec=SPOTIFY_ARTIST_DETAILS_OPERATION,
            cost_calculator=self.cost_tracker.calculate_spotify_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            api_calls_factory=lambda details_result: details_result[1],
            metadata_factory=_metadata,
        )
        artist_details, api_calls = details_result

        logger.info(
            "Artist details extraction completed",
            extra={
                "artist_id": artist_id,
                "artist_name": artist_details.get("name", "unknown"),
                "api_calls": api_calls,
                "response_time_ms": int(response_time * 1000),
            },
        )

        return artist_details

    async def get_artist_payloads_batch(
        self,
        artist_ids: list[str],
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> dict[str, dict[str, Any]]:
        if not artist_ids:
            return {}

        async def _operation() -> list[Any]:
            return await self._query_service.get_artists_batch_payloads(artist_ids)

        def _metadata(payloads_result: list[Any]) -> dict[str, Any]:
            return {
                "artist_count": len(artist_ids),
                "returned": len(payloads_result),
            }

        payloads, response_time = await self._run_tracked_operation(
            spec=SPOTIFY_ARTISTS_BATCH_OPERATION,
            cost_calculator=self.cost_tracker.calculate_spotify_cost,
            operation=_operation,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            metadata_factory=_metadata,
        )

        logger.info(
            "Spotify artists batch completed",
            extra={
                "artist_count": len(artist_ids),
                "returned": len(payloads),
                "response_time_ms": int(response_time * 1000),
            },
        )

        payload_map: dict[str, dict[str, Any]] = {}
        for payload in payloads:
            if not payload.id:
                continue
            payload_map[payload.id] = payload.model_dump()
        return payload_map

    async def get_artist_albums(
        self,
        artist_id: str,
        album_type: str = "album,single,appears_on,compilation",
        market: str = SPOTIFY_DEFAULT_MARKET,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        return await self._query_service.get_artist_albums(
            artist_id,
            album_type=album_type,
            market=market,
            limit=limit,
            offset=offset,
        )

    async def get_artist_top_tracks(
        self,
        artist_id: str,
        market: str = SPOTIFY_DEFAULT_MARKET,
        limit: int = 10,
    ) -> dict[str, Any]:
        return await self._query_service.get_artist_top_tracks(
            artist_id,
            market=market,
            limit=limit,
        )

    async def get_related_artists(self, artist_id: str) -> dict[str, Any]:
        return await self._query_service.get_related_artists(artist_id)

    @staticmethod
    def _process_artist_data(
        artist: dict[str, Any], *, include_external: bool = False
    ) -> dict[str, Any]:
        return SpotifyResultParser.process_artist_data(artist, include_external=include_external)

    def is_spotify_profile_valid(self, spotify_data: dict[str, Any] | None) -> bool:
        return SpotifyResultParser.is_profile_valid(spotify_data)

    @staticmethod
    def _get_current_timestamp() -> str:
        return SpotifyResultParser.get_current_timestamp()

    def search_venues_by_artist(
        self, artist_name: str, location: str | None = None
    ) -> dict[str, Any]:
        logger.info("Venue search requested for artist: %s", artist_name)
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
                "timestamp": SpotifyResultParser.get_current_timestamp(),
                "note": "Spotify API does not provide venue information directly",
            },
        }


__all__ = [
    "SpotifyExtractor",
    "SpotifyAPIError",
    "SpotifyConfigurationError",
    "SpotifyRequestError",
    "SPOTIFY_MAX_RETRIES",
]
