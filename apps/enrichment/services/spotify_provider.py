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

from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.enrichment.protocols import EnrichmentData, EnrichmentProviderProtocol
from apps.enrichment.services.entity_validator import EntityValidator
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)

# Spotify enrichment configuration
SPOTIFY_ENRICHMENT_LIMIT = 5  # Number of artists to search when enriching entities
SEARCH_CONTEXT_MAX_TOKENS = 75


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
        location_hint: str | None = None,
        search_context: str = "",
        user_provided_urls: list[str] | None = None,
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
        entity_name = entity.get("name", "")
        if not entity_name:
            return None

        # Check for user-provided Spotify URL first (skip API call)
        known_spotify_url = entity.get("known_urls", {}).get("spotify")
        if known_spotify_url:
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
            else:
                logger.warning(
                    f"     ⚠️  Invalid Spotify URL rejected: {known_spotify_url} - falling back to API search"
                )

        # Search Spotify API
        query = self._build_search_query(
            entity_name, search_context=search_context, location_hint=location_hint
        )

        try:
            artists = await asyncio.to_thread(
                self._search_artists_sync,
                query,
                poster_id,
                run_id,
                stage,
            )
            if not artists:
                return None

            # Find best match (exact match preferred)
            best_artist = self._find_best_match(artists, entity_name)
            if not best_artist:
                return None

            artist_id = best_artist.get("id", "")
            if not artist_id:
                return None

            # Fetch full artist details
            spotify_data = await asyncio.to_thread(
                self._fetch_artist_details_sync,
                artist_id,
                best_artist,
                entity_name,
                poster_id,
                run_id,
                stage,
            )

            if not spotify_data:
                return None

            # Validate profile has meaningful content
            if not self._extractor.is_spotify_profile_valid(spotify_data):
                logger.warning(
                    f"     ⚠️  Spotify profile rejected (empty): {best_artist.get('name')} "
                    f"(followers: {spotify_data.get('followers', 0)}, "
                    f"popularity: {spotify_data.get('popularity', 0)})"
                )
                return None

            logger.info(f"     🎵 Spotify: {best_artist.get('name')}")
            return EnrichmentData(
                description="",
                provider_data=spotify_data,
                provider_name=self.provider_name,
            )

        except Exception as e:
            logger.warning(f"     ⚠️  Spotify enrichment failed: {e}")
            return None

    def _find_best_match(
        self, artists: list[dict[str, Any]], entity_name: str
    ) -> dict[str, Any] | None:
        """
        Find best matching artist from search results.

        Prefers exact name match, falls back to first result.

        @param artists: List of artists from search
        @type artists: list[dict[str, Any]]
        @param entity_name: Original entity name
        @type entity_name: str
        @return: Best matching artist dict or None
        @rtype: Optional[dict[str, Any]]
        """
        if not artists:
            return None

        entity_name_lower = entity_name.lower().strip()

        for artist in artists:
            artist_name = artist.get("name", "").lower().strip()
            if artist_name == entity_name_lower:
                return artist

        return artists[0]

    def _build_search_query(
        self,
        entity_name: str,
        *,
        search_context: str,
        location_hint: str | None,
    ) -> str:
        query_parts = [entity_name.strip()]
        if search_context:
            query_parts.append(search_context.strip())
        if location_hint:
            query_parts.append(location_hint.strip())
        query = " ".join(part for part in query_parts if part).strip()
        return query[:SEARCH_CONTEXT_MAX_TOKENS] if len(query) > SEARCH_CONTEXT_MAX_TOKENS else query

    def _search_artists_sync(
        self,
        query: str,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> list[dict[str, Any]]:
        return self._extractor.search_artists(
            query,
            limit=SPOTIFY_ENRICHMENT_LIMIT,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

    def _fetch_artist_details_sync(
        self,
        artist_id: str,
        basic_artist: dict[str, Any],
        entity_name: str,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> dict[str, Any] | None:
        spotify_url = f"https://open.spotify.com/artist/{artist_id}"

        try:
            artist_details = self._extractor.get_artist_details(
                artist_id=artist_id,
                include_top_tracks=True,
                max_tracks=3,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            return {
                "url": spotify_url,
                "uri": basic_artist.get("uri", ""),
                "genres": basic_artist.get("genres", []),
                "followers": artist_details.get("followers", {}).get("total", 0),
                "popularity": artist_details.get("popularity", 0),
                "name": basic_artist.get("name", entity_name),
                "top_tracks": artist_details.get("top_tracks", {}).get("tracks", []),
                "albums": artist_details.get("albums", {}).get("items", []),
            }

        except Exception as e:
            logger.warning(f"     ⚠️  Failed to fetch Spotify details: {e}")
            return {
                "url": spotify_url,
                "uri": basic_artist.get("uri", ""),
                "genres": basic_artist.get("genres", []),
                "followers": basic_artist.get("followers", {}).get("total", 0),
                "popularity": basic_artist.get("popularity", 0),
                "name": basic_artist.get("name", entity_name),
            }

    async def _fetch_artist_details(
        self,
        artist_id: str,
        basic_artist: dict[str, Any],
        entity_name: str,
        *,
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
        spotify_url = f"https://open.spotify.com/artist/{artist_id}"

        try:
            artist_details = self._extractor.get_artist_details(
                artist_id=artist_id,
                include_top_tracks=True,
                max_tracks=3,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            return {
                "url": spotify_url,
                "uri": basic_artist.get("uri", ""),
                "genres": basic_artist.get("genres", []),
                "followers": artist_details.get("followers", {}).get("total", 0),
                "popularity": artist_details.get("popularity", 0),
                "name": basic_artist.get("name", entity_name),
                "top_tracks": artist_details.get("top_tracks", {}).get("tracks", []),
                "albums": artist_details.get("albums", {}).get("items", []),
            }

        except Exception as e:
            logger.warning(f"     ⚠️  Failed to fetch Spotify details: {e}")
            # Fallback to basic data
            return {
                "url": spotify_url,
                "uri": basic_artist.get("uri", ""),
                "genres": basic_artist.get("genres", []),
                "followers": basic_artist.get("followers", {}).get("total", 0),
                "popularity": basic_artist.get("popularity", 0),
                "name": basic_artist.get("name", entity_name),
            }


# Type assertion to verify protocol compliance
_: EnrichmentProviderProtocol = SpotifyEnrichmentProvider(
    spotify_extractor=None,  # type: ignore[arg-type] - runtime type check only
)
