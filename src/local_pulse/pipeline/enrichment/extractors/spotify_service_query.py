"""Spotify query service for transforming API responses."""

import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

import sentry_sdk

from local_pulse.pipeline.enrichment.constants import (
    SPOTIFY_DEFAULT_MARKET,
    SPOTIFY_MAX_BATCH_IDS,
    SPOTIFY_MAX_RELATED_ARTISTS,
    SPOTIFY_OBSCURE_FOLLOWERS,
    SPOTIFY_OBSCURE_POPULARITY,
    SPOTIFY_RECOMMENDATIONS_LIMIT,
)
from local_pulse.pipeline.enrichment.extractors.provider_query_executor import ProviderQueryExecutor
from local_pulse.pipeline.enrichment.extractors.spotify_errors import (
    SpotifyAPIError,
    SpotifyRequestError,
    SpotifyResponseError,
)
from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser
from local_pulse.pipeline.enrichment.extractors.spotify_service_client import SpotifyClient
from local_pulse.pipeline.enrichment.extractors.spotify_service_models import (
    SpotifyAlbumsResponsePayload,
    SpotifyArtistPayload,
    SpotifyArtistsResponsePayload,
    SpotifySearchResponsePayload,
    SpotifyTracksResponsePayload,
    TModel,
)
from local_pulse.shared.constants import HTTP_NOT_FOUND

logger = logging.getLogger(__name__)
TResult = TypeVar("TResult")


def _resolve_sentry_sdk() -> Any:
    """Prefer compatibility module's sentry object when available."""
    try:
        from local_pulse.pipeline.enrichment.extractors import (
            spotify_services as compatibility_module,
        )

        compatibility_sentry = getattr(compatibility_module, "sentry_sdk", None)
        if compatibility_sentry is not None:
            return compatibility_sentry
    except Exception:
        # Fall back to local sentry_sdk import if compatibility module is unavailable.
        pass
    return sentry_sdk


@dataclass
class SpotifyQueryService:
    """Query Spotify API and transform responses."""

    client: SpotifyClient
    parser: SpotifyResultParser
    _query_executor: ProviderQueryExecutor = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._query_executor = ProviderQueryExecutor(
            provider_name="Spotify",
            logger=logger,
            response_error_cls=SpotifyResponseError,
            api_error_cls=SpotifyAPIError,
        )

    def _validate_response(
        self,
        model: type[TModel],
        payload: dict[str, Any],
        *,
        context: str,
    ) -> TModel:
        return self._query_executor.validate_response(
            model,
            payload,
            context=context,
        )

    async def _run_query(
        self,
        *,
        operation: Callable[[], Awaitable[TResult]],
        context: str,
        expected_exceptions: tuple[type[Exception], ...] = (),
        expected_log_template: str | None = None,
        expected_error_message: str | None = None,
        pass_through: tuple[type[Exception], ...] = (),
        unexpected_error_message: str,
        unexpected_log_template: str | None = None,
    ) -> TResult:
        return await self._query_executor.execute(
            operation=operation,
            context=context,
            expected_exceptions=expected_exceptions,
            expected_log_template=expected_log_template,
            expected_error_message=expected_error_message,
            pass_through=pass_through,
            unexpected_error_message=unexpected_error_message,
            unexpected_log_template=unexpected_log_template,
        )

    async def search_artists(
        self,
        *,
        query: str,
        limit: int,
        market: str,
        include_external: bool,
    ) -> list[dict[str, Any]]:
        async def _operation() -> list[dict[str, Any]]:
            results = await self.client.search_artists(
                query=query,
                limit=limit,
                market=market,
                include_external=include_external,
            )
            parsed = self._validate_response(
                SpotifySearchResponsePayload,
                results,
                context="artist search",
            )
            artists = parsed.artists.items
            return [
                self.parser.process_artist_data(
                    artist.model_dump(),
                    include_external=include_external,
                )
                for artist in artists
            ]

        return await self._run_query(
            operation=_operation,
            context="artist search",
            expected_exceptions=(SpotifyRequestError,),
            expected_log_template="Spotify API search failed: %s",
            expected_error_message="Failed to search artists: {error}",
            pass_through=(SpotifyResponseError,),
            unexpected_error_message="Unexpected error during artist search: {error}",
            unexpected_log_template="Unexpected error during artist search: %s",
        )

    async def get_artists_batch_payloads(
        self,
        artist_ids: Sequence[str],
    ) -> list[SpotifyArtistPayload]:
        cleaned_ids = self._normalize_artist_ids(artist_ids)
        if not cleaned_ids:
            return []

        async def _operation() -> list[SpotifyArtistPayload]:
            results = await self.client.get_artists(cleaned_ids)
            parsed = self._validate_response(
                SpotifyArtistsResponsePayload,
                results,
                context="artists batch",
            )
            payloads: list[SpotifyArtistPayload] = []
            for artist in parsed.artists:
                if artist is None or not artist.id:
                    continue
                payloads.append(artist)
            return payloads

        return await self._run_query(
            operation=_operation,
            context="artists batch",
            expected_exceptions=(SpotifyRequestError,),
            expected_log_template="Spotify API artists batch failed: %s",
            expected_error_message="Failed to fetch artists batch: {error}",
            pass_through=(SpotifyResponseError,),
            unexpected_error_message="Unexpected error during artists batch: {error}",
            unexpected_log_template="Unexpected error during artists batch: %s",
        )

    async def get_artist_details(
        self,
        artist_id: str,
        *,
        artist_payload: SpotifyArtistPayload | dict[str, Any] | None = None,
        include_albums: bool,
        include_top_tracks: bool,
        include_related_artists: bool,
        market: str,
        max_albums: int,
        max_tracks: int,
    ) -> tuple[dict[str, Any], int]:
        async def _operation() -> tuple[dict[str, Any], int]:
            resolved_payload, is_prefetched = self._resolve_artist_payload(
                artist_id,
                artist_payload,
                context="artist detail",
            )
            if resolved_payload is None:
                resolved_payload = await self._fetch_artist_payload(
                    artist_id,
                    context="artist detail",
                )
                is_prefetched = False

            artist_details = self._build_artist_details(
                resolved_payload,
                market=market,
                include_albums=include_albums,
                include_top_tracks=include_top_tracks,
                include_related_artists=include_related_artists,
                max_albums=max_albums,
                max_tracks=max_tracks,
            )
            api_calls = 0 if is_prefetched else 1
            api_calls += await self._append_optional_sections(
                artist_details=artist_details,
                artist_id=artist_id,
                artist_payload=resolved_payload,
                include_albums=include_albums,
                include_top_tracks=include_top_tracks,
                include_related_artists=include_related_artists,
                market=market,
                max_albums=max_albums,
                max_tracks=max_tracks,
            )
            return artist_details, api_calls

        return await self._run_query(
            operation=_operation,
            context="artist details",
            expected_exceptions=(SpotifyRequestError,),
            expected_log_template="Spotify API artist details failed: %s",
            expected_error_message="Failed to get artist details: {error}",
            pass_through=(SpotifyResponseError,),
            unexpected_error_message="Unexpected error during artist details extraction: {error}",
            unexpected_log_template="Unexpected error during artist details extraction: %s",
        )

    async def get_artist_albums(
        self,
        artist_id: str,
        *,
        album_type: str,
        market: str,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        try:
            albums_response = await self.client.get_artist_albums(
                artist_id=artist_id,
                album_type=album_type,
                market=market,
                limit=limit,
                offset=offset,
            )
            parsed = self._validate_response(
                SpotifyAlbumsResponsePayload,
                albums_response,
                context="artist albums",
            )
            albums = [self.parser.process_album_data(album) for album in parsed.items]

            return {
                "total": parsed.total,
                "limit": parsed.limit,
                "offset": parsed.offset,
                "items": albums,
                "metadata": {
                    "album_type": album_type,
                    "market": market,
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                },
            }
        except SpotifyRequestError as exc:
            raise SpotifyAPIError(f"Failed to get artist albums: {exc}") from exc
        except SpotifyResponseError:
            raise

    async def get_artist_top_tracks(
        self,
        artist_id: str,
        *,
        market: str,
        limit: int,
    ) -> dict[str, Any]:
        try:
            top_tracks_response = await self.client.get_artist_top_tracks(
                artist_id=artist_id, market=market
            )
            parsed = self._validate_response(
                SpotifyTracksResponsePayload,
                top_tracks_response,
                context="artist top tracks",
            )
            tracks = [self.parser.process_track_data(track) for track in parsed.tracks[:limit]]
            return {
                "tracks": tracks,
                "market": market,
                "metadata": {
                    "extraction_timestamp": self.parser.get_current_timestamp(),
                    "tracks_count": len(tracks),
                },
            }
        except SpotifyRequestError as exc:
            raise SpotifyAPIError(f"Failed to get top tracks: {exc}") from exc
        except SpotifyResponseError:
            raise

    async def get_related_artists(
        self,
        artist_id: str,
        *,
        artist_payload: SpotifyArtistPayload | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            validation = await self._validate_artist_for_recommendations(
                artist_id,
                artist_payload=artist_payload,
            )
            if validation is not None:
                return validation

            recommendations = await self._fetch_recommendations(artist_id)
            if recommendations is None:
                return await self._try_top_tracks_fallback(artist_id)

            related_artists = await self._extract_artists_from_tracks(
                tracks=recommendations.get("tracks", []),
                exclude_artist_id=artist_id,
            )

            return {
                "artists": related_artists,
                "count": len(related_artists),
                "metadata": {"extraction_timestamp": self.parser.get_current_timestamp()},
            }
        except SpotifyRequestError as exc:
            raise SpotifyAPIError(f"Failed to get related artists: {exc}") from exc
        except SpotifyResponseError:
            raise

    def _normalize_artist_ids(self, artist_ids: Sequence[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for artist_id in artist_ids:
            if not isinstance(artist_id, str):
                continue
            trimmed = artist_id.strip()
            if not trimmed or trimmed in seen:
                continue
            cleaned.append(trimmed)
            seen.add(trimmed)
            if len(cleaned) >= SPOTIFY_MAX_BATCH_IDS:
                break
        return cleaned

    def _parse_artist_payload(
        self,
        payload: SpotifyArtistPayload | dict[str, Any],
        *,
        context: str,
    ) -> SpotifyArtistPayload:
        if isinstance(payload, SpotifyArtistPayload):
            return payload
        return self._validate_response(
            SpotifyArtistPayload,
            payload,
            context=context,
        )

    def _resolve_artist_payload(
        self,
        artist_id: str,
        payload: SpotifyArtistPayload | dict[str, Any] | None,
        *,
        context: str,
    ) -> tuple[SpotifyArtistPayload | None, bool]:
        if payload is None:
            return None, False
        parsed = self._parse_artist_payload(payload, context=context)
        if parsed.id and parsed.id != artist_id:
            logger.debug(
                "Provided artist payload id mismatch for %s (got %s)",
                artist_id,
                parsed.id,
            )
            return None, False
        return parsed, True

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

    def _build_artist_details(
        self,
        artist_payload: SpotifyArtistPayload,
        *,
        market: str,
        include_albums: bool,
        include_top_tracks: bool,
        include_related_artists: bool,
        max_albums: int,
        max_tracks: int,
    ) -> dict[str, Any]:
        artist_details = self.parser.process_artist_data(
            artist_payload.model_dump(),
            include_external=True,
        )
        artist_details["extraction_metadata"] = self._build_metadata(
            market=market,
            include_albums=include_albums,
            include_top_tracks=include_top_tracks,
            include_related_artists=include_related_artists,
            max_albums=max_albums,
            max_tracks=max_tracks,
        )
        return artist_details

    async def _append_optional_sections(
        self,
        *,
        artist_details: dict[str, Any],
        artist_id: str,
        artist_payload: SpotifyArtistPayload | None = None,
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
            artist_details["albums"] = await self._safe_fetch_albums(
                artist_id=artist_id,
                market=market,
                limit=max_albums,
            )

        if include_top_tracks:
            api_calls += 1
            artist_details["top_tracks"] = await self._safe_fetch_top_tracks(
                artist_id=artist_id,
                market=market,
                limit=max_tracks,
            )

        if include_related_artists:
            api_calls += 1
            artist_details["related_artists"] = await self._safe_fetch_related_artists(
                artist_id,
                artist_payload=artist_payload,
            )

        return api_calls

    async def _safe_fetch_albums(
        self, *, artist_id: str, market: str, limit: int
    ) -> dict[str, Any]:
        try:
            return await self.get_artist_albums(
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

    async def _safe_fetch_top_tracks(
        self, *, artist_id: str, market: str, limit: int
    ) -> dict[str, Any]:
        try:
            return await self.get_artist_top_tracks(artist_id, market=market, limit=limit)
        except Exception as exc:
            # Safe fallback: top tracks are optional for artist detail response.
            logger.warning("Failed to fetch top tracks for artist %s: %s", artist_id, exc)
            return {"error": str(exc), "tracks": []}

    async def _safe_fetch_related_artists(
        self,
        artist_id: str,
        *,
        artist_payload: SpotifyArtistPayload | None = None,
    ) -> dict[str, Any]:
        try:
            return await self.get_related_artists(artist_id, artist_payload=artist_payload)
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

    async def _validate_artist_for_recommendations(
        self,
        artist_id: str,
        *,
        artist_payload: SpotifyArtistPayload | dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        try:
            resolved_payload, _ = self._resolve_artist_payload(
                artist_id,
                artist_payload,
                context="recommendations artist",
            )
            if resolved_payload is None:
                resolved_payload = await self._fetch_artist_payload(
                    artist_id,
                    context="recommendations artist",
                )
            followers = (
                resolved_payload.followers.total if resolved_payload.followers is not None else 0
            )
            popularity = resolved_payload.popularity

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
        except SpotifyResponseError:
            raise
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

    async def _fetch_recommendations(self, artist_id: str) -> dict[str, Any] | None:
        try:
            response = await self.client.get_recommendations(
                artist_id=artist_id,
                limit=SPOTIFY_RECOMMENDATIONS_LIMIT,
            )
            parsed = self._validate_response(
                SpotifyTracksResponsePayload,
                response,
                context="recommendations",
            )
            return parsed.model_dump()
        except SpotifyResponseError:
            raise
        except SpotifyRequestError as exc:
            http_status = getattr(exc, "status_code", None)
            if http_status == HTTP_NOT_FOUND:
                with _resolve_sentry_sdk().configure_scope() as scope:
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

    async def _extract_artists_from_tracks(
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
                artist_payload = await self._fetch_artist_payload(
                    artist_id_from_track,
                    context="related artist",
                )
                related_artists.append(self.parser.process_artist_data(artist_payload.model_dump()))
                if len(related_artists) >= SPOTIFY_MAX_RELATED_ARTISTS:
                    break
            except SpotifyResponseError:
                raise
            except Exception as exc:
                logger.debug("Failed to get details for artist %s: %s", artist_id_from_track, exc)
                continue

        return related_artists

    async def _fetch_artist_payload(
        self,
        artist_id: str,
        *,
        context: str,
    ) -> SpotifyArtistPayload:
        artist_info = await self.client.get_artist(artist_id)
        return self._validate_response(
            SpotifyArtistPayload,
            artist_info,
            context=context,
        )

    async def _try_top_tracks_fallback(self, artist_id: str) -> dict[str, Any]:
        try:
            top_tracks = await self.client.get_artist_top_tracks(
                artist_id=artist_id,
                market=SPOTIFY_DEFAULT_MARKET,
            )
            parsed = self._validate_response(
                SpotifyTracksResponsePayload,
                top_tracks,
                context="top tracks fallback",
            )
            tracks = parsed.tracks[:SPOTIFY_RECOMMENDATIONS_LIMIT]
            related_artists = await self._extract_artists_from_tracks(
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
        except SpotifyResponseError:
            raise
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
