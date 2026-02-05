"""
Spotify Enrichment Provider - Adapter implementing EnrichmentProviderProtocol

Purpose:
    Wraps SpotifyExtractor to implement the EnrichmentProviderProtocol interface.
    This adapter enables SpotifyExtractor to be used with the provider registry
    pattern for DIP and OCP compliance.

Design Principles:
    - Adapter Pattern: Wraps existing SpotifyExtractor without modifying it
    - DIP: Implements EnrichmentProviderProtocol abstraction
    - OCP: Can be registered alongside future providers without code changes
    - ISP: Minimal interface focused on enrichment
"""

import asyncio
import logging
from typing import Any

from apps.pipeline.enrichment.extractors.spotify_errors import SpotifyResponseError
from apps.pipeline.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.pipeline.enrichment.protocols import EnrichmentData, EnrichmentProviderProtocol
from apps.pipeline.enrichment.services.entity_validator import EntityValidator
from apps.shared.constants import (
    SPOTIFY_API_CONCURRENCY_LIMIT,
    SPOTIFY_CANDIDATE_DETAILS_CONCURRENCY_LIMIT,
    SPOTIFY_FOLLOWERS_SCALE,
    SPOTIFY_MIN_MATCH_SCORE,
    SPOTIFY_SCORE_WEIGHT_FOLLOWERS,
    SPOTIFY_SCORE_WEIGHT_NAME,
    SPOTIFY_SCORE_WEIGHT_POPULARITY,
)
from apps.shared.entity_types import EntityType
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

# Spotify enrichment configuration
SPOTIFY_ENRICHMENT_LIMIT = 3  # Number of artists to search when enriching entities


class SpotifyEnrichmentProvider:
    """
    Spotify enrichment provider implementing EnrichmentProviderProtocol.

    Adapts SpotifyExtractor to the protocol interface, enabling it to be
    used in the enrichment provider registry alongside other providers.

    This provider enriches musical entities (performers, DJs, bands) with
    Spotify metadata including artist URL, followers, popularity, genres,
    top tracks, and albums.
    """

    def __init__(
        self,
        spotify_extractor: SpotifyExtractor,
        entity_validator: EntityValidator | None = None,
    ) -> None:
        """
        Initialize Spotify enrichment provider.

        @param spotify_extractor: Configured SpotifyExtractor instance
        @type spotify_extractor: SpotifyExtractor
        @param entity_validator: Optional validator for URL validation
        @type entity_validator: Optional[EntityValidator]
        """
        self._extractor = spotify_extractor
        self._validator = entity_validator or EntityValidator()
        self._spotify_semaphore = asyncio.Semaphore(SPOTIFY_API_CONCURRENCY_LIMIT)

    @property
    def provider_name(self) -> str:
        """Return provider identifier."""
        return "spotify"

    def get_extractor(self) -> SpotifyExtractor:
        """
        Get the underlying SpotifyExtractor instance.

        This method allows polymorphic access to the extractor without
        requiring isinstance() checks (LSP compliance).

        @return: The SpotifyExtractor instance
        @rtype: SpotifyExtractor
        """
        return self._extractor

    def can_enrich(self, entity_type: str) -> bool:
        """
        Check if this provider can enrich the given entity type.

        Spotify can only enrich musical entities (performers, DJs, bands, etc.).

        @param entity_type: Entity type string
        @type entity_type: str
        @return: True if entity is a musical type
        @rtype: bool
        """
        normalized_type = EntityType.normalize(entity_type)
        return normalized_type.is_musical

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> EnrichmentData | None:
        """
        Enrich entity with Spotify data.

        First checks for user-provided Spotify URL (skips API call if valid).
        Then searches Spotify API for best match.
        Validates profile has meaningful content before returning.

        @param entity: Entity with 'name' and 'entity_type' keys
        @type entity: dict[str, Any]
        @param poster_id: Poster ID for cost tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for cost tracking
        @type run_id: Optional[str]
        @param stage: Processing stage for cost tracking
        @type stage: Optional[str]
        @return: EnrichmentData with Spotify results, or None if no match
        @rtype: Optional[EnrichmentData]
        """
        entity_name = self._extract_entity_name(entity)
        if not entity_name:
            return None

        # Check for user-provided Spotify URL first (skip API call)
        user_provided = self._try_user_provided_url(entity)
        if user_provided is not None:
            return user_provided

        # Search Spotify API
        try:
            artists = await self._search_spotify_artists(
                entity_name,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if not artists:
                return None

            artist_payloads = await self._fetch_artist_payloads_batch(
                artists,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            # Fetch full artist details for top candidates
            candidate_payloads: list[dict[str, Any]] = []
            detail_semaphore = asyncio.Semaphore(SPOTIFY_CANDIDATE_DETAILS_CONCURRENCY_LIMIT)

            async def _fetch_candidate_payload(
                artist: dict[str, Any],
            ) -> dict[str, Any] | None:
                artist_id = artist.get("id", "")
                if not artist_id:
                    return None
                artist_payload = artist_payloads.get(artist_id)
                async with detail_semaphore:
                    return await self._fetch_artist_details(
                        artist_id,
                        artist,
                        entity_name,
                        artist_payload=artist_payload,
                        poster_id=poster_id,
                        run_id=run_id,
                        stage=stage,
                    )

            tasks = [asyncio.create_task(_fetch_candidate_payload(artist)) for artist in artists]
            if tasks:
                results = await asyncio.gather(*tasks)
                for payload in results:
                    if payload and self._extractor.is_spotify_profile_valid(payload):
                        candidate_payloads.append(payload)

            if not candidate_payloads:
                return None

            confident_payloads = [
                payload for payload in candidate_payloads if self._is_confident_match(payload)
            ]
            if not confident_payloads:
                logger.info("     🎵 Spotify: no confident match for %s", entity_name)
                return None

            # Find best match for backward compatibility (used outside matcher)
            best_artist = self._find_best_match(artists, entity_name)
            best_payload = None
            if best_artist:
                best_id = best_artist.get("id")
                best_payload = next((p for p in confident_payloads if p.get("id") == best_id), None)
            if best_payload is None:
                best_payload = max(
                    confident_payloads,
                    key=lambda payload: payload.get("match_score", 0.0),
                )

            logger.info(
                f"     🎵 Spotify: {best_payload.get('name')} "
                f"(candidates: {len(confident_payloads)})"
            )
            best_payload = dict(best_payload)
            enrichment = self._build_enrichment_data(best_payload)
            enrichment.provider_data["candidates"] = confident_payloads
            return enrichment

        except SpotifyResponseError as exc:
            logger.error("     ❌ Spotify response validation failed: %s", exc)
            raise
        except Exception as e:
            # Spotify enrichment is optional; fail gracefully so other providers can proceed.
            logger.warning(f"     ⚠️  Spotify enrichment failed: {e}")
            return None

    def _extract_entity_name(self, entity: dict[str, Any]) -> str | None:
        name_value = entity.get("name", "")
        if not isinstance(name_value, str):
            return None
        entity_name = name_value.strip()
        return entity_name or None

    def _try_user_provided_url(self, entity: dict[str, Any]) -> EnrichmentData | None:
        known_spotify_url = entity.get("known_urls", {}).get("spotify")
        if not known_spotify_url:
            return None
        if self._validator.is_valid_spotify_artist_url(known_spotify_url):
            logger.info(f"     🎵 Spotify (user-provided): {known_spotify_url}")
            return EnrichmentData(
                description="",
                provider_data={
                    "url": known_spotify_url,
                    "source": "user_provided",
                },
                provider_name=self.provider_name,
            )
        logger.warning(
            f"     ⚠️  Invalid Spotify URL rejected: {known_spotify_url} - falling back to API search"
        )
        return None

    async def _search_spotify_artists(
        self,
        entity_name: str,
        *,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> list[dict[str, Any]]:
        async with self._spotify_semaphore:
            return await self._extractor.search_artists(
                entity_name,
                limit=SPOTIFY_ENRICHMENT_LIMIT,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

    def _build_enrichment_data(self, spotify_data: dict[str, Any]) -> EnrichmentData:
        return EnrichmentData(
            description="",
            provider_data=spotify_data,
            provider_name=self.provider_name,
        )

    def _find_best_match(
        self, artists: list[dict[str, Any]], entity_name: str
    ) -> dict[str, Any] | None:
        """
        Find best matching artist from search results.

        Prefers exact name match, then validated fuzzy match. Returns None when
        no acceptable name match is found.

        @param artists: List of artists from search
        @type artists: list[dict[str, Any]]
        @param entity_name: Original entity name
        @type entity_name: str
        @return: Best matching artist dict or None
        @rtype: Optional[dict[str, Any]]
        """
        if not artists:
            return None

        for artist in artists:
            artist_name = artist.get("name")
            if isinstance(artist_name, str) and self._validator.is_spotify_artist_name_exact_match(
                entity_name, artist_name
            ):
                return artist

        for artist in artists:
            artist_name = artist.get("name")
            if isinstance(artist_name, str) and self._validator.is_spotify_artist_name_match(
                entity_name, artist_name
            ):
                return artist

        return None

    async def _fetch_artist_details(
        self,
        artist_id: str,
        basic_artist: dict[str, Any],
        entity_name: str,
        *,
        artist_payload: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Fetch full artist details including top tracks for validation.

        @param artist_id: Spotify artist ID
        @type artist_id: str
        @param basic_artist: Basic artist data from search
        @type basic_artist: dict[str, Any]
        @param entity_name: Original entity name for fallback
        @type entity_name: str
        @param poster_id: Poster ID for cost tracking
        @param run_id: Run ID for cost tracking
        @param stage: Stage name for cost tracking
        @return: Full Spotify data dict or None on failure
        @rtype: Optional[dict[str, Any]]
        """
        spotify_url = f"{settings.spotify_web_base_url}/artist/{artist_id}"

        try:
            async with self._spotify_semaphore:
                artist_details = await self._extractor.get_artist_details(
                    artist_id=artist_id,
                    artist_payload=artist_payload,
                    include_top_tracks=True,
                    max_tracks=5,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

            return self._build_spotify_payload(
                spotify_url,
                basic_artist,
                entity_name,
                artist_details=artist_details,
            )

        except Exception as e:
            logger.warning(f"     ⚠️  Failed to fetch Spotify details: {e}")
            # Fallback to basic data
            return self._build_spotify_payload(spotify_url, basic_artist, entity_name)

    async def _fetch_artist_payloads_batch(
        self,
        artists: list[dict[str, Any]],
        *,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> dict[str, dict[str, Any]]:
        artist_ids: list[str] = []
        for artist in artists:
            artist_id = artist.get("id")
            if not isinstance(artist_id, str):
                continue
            trimmed = artist_id.strip()
            if trimmed:
                artist_ids.append(trimmed)
        if not artist_ids:
            return {}
        try:
            async with self._spotify_semaphore:
                return await self._extractor.get_artist_payloads_batch(
                    artist_ids=artist_ids,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )
        except Exception as exc:
            logger.warning("     ⚠️  Spotify batch payload fetch failed: %s", exc)
            return {}

    def _build_spotify_payload(
        self,
        spotify_url: str,
        basic_artist: dict[str, Any],
        entity_name: str,
        *,
        artist_details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        artist_name = basic_artist.get("name", entity_name)
        name_confidence = self._validator.get_spotify_name_confidence(entity_name, artist_name)
        followers_value = 0
        followers_payload = basic_artist.get("followers", {})
        if isinstance(followers_payload, dict):
            followers_value = followers_payload.get("total", 0)
        popularity_value = basic_artist.get("popularity", 0) or 0

        followers_score = min((followers_value or 0) / SPOTIFY_FOLLOWERS_SCALE, 1.0)
        popularity_score = min((popularity_value or 0) / 100, 1.0)

        match_score = 0.0
        if name_confidence["score"] > 0:
            match_score = (
                name_confidence["score"] * SPOTIFY_SCORE_WEIGHT_NAME
                + popularity_score * SPOTIFY_SCORE_WEIGHT_POPULARITY
                + followers_score * SPOTIFY_SCORE_WEIGHT_FOLLOWERS
            )

        payload = {
            "id": basic_artist.get("id", ""),
            "url": spotify_url,
            "uri": basic_artist.get("uri", ""),
            "genres": basic_artist.get("genres", []),
            "followers": followers_value,
            "popularity": popularity_value,
            "name": artist_name,
            "match_confidence": name_confidence["label"],
            "match_score": round(match_score, 4),
        }
        if artist_details:
            payload.update(
                {
                    "top_tracks": artist_details.get("top_tracks", {}).get("tracks", []),
                    "albums": artist_details.get("albums", {}).get("items", []),
                }
            )
        return payload

    @staticmethod
    def _is_confident_match(payload: dict[str, Any]) -> bool:
        match_confidence = payload.get("match_confidence")
        if match_confidence in (None, "none"):
            return False
        match_score = payload.get("match_score")
        if not isinstance(match_score, (int, float)):
            return False
        return match_score >= SPOTIFY_MIN_MATCH_SCORE


# Type assertion to verify protocol compliance
_: EnrichmentProviderProtocol = SpotifyEnrichmentProvider(
    spotify_extractor=None,  # type: ignore[arg-type] - runtime type check only
)
