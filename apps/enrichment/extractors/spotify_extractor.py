"""
Spotify API Extractor - Music Metadata and Artist Information Retrieval

Purpose:
    Standalone utility for querying the Spotify Web API to retrieve comprehensive
    artist information, track metadata, album details, and related musical data.
    Provides a simple interface for music research tasks with extensive error
    handling and response validation.

Critical Components:
    - SpotifyExtractor: Main class handling API communication and response processing
    - search_artists(): Primary method for artist discovery and search
    - get_artist_details(): Comprehensive artist information extraction
    - get_artist_albums(): Album discography retrieval
    - get_artist_top_tracks(): Popular tracks extraction
    - get_related_artists(): Similar artist discovery
    - Response validation and error handling for network and API failures
    - Environment-based configuration using python-dotenv

Navigation Guide:
    1. Start with SpotifyExtractor.search_artists() for artist discovery
    2. Use get_artist_details() for comprehensive artist information
    3. Configuration loaded from .env file (SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET required)
    4. Error handling in _handle_api_error() for different failure modes
    5. Response structure documented in method docstrings

Design Decisions:
    - Simple functional approach over complex OOP patterns
    - Synchronous API calls for simplicity (async not required for this use case)
    - Comprehensive logging for debugging and monitoring
    - Graceful error handling with informative error messages
    - Environment-based configuration for security
    - Lightweight core with optional Rich display via utilities
    - Integration with existing cost tracking system

Dependencies:
    - Used by: Music research agents, artist enrichment workflows
    - Depends on: spotipy, python-dotenv, logging, requests
    - External: Spotify Web API (requires Client ID and Client Secret)

Example Usage:
    from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor

    extractor = SpotifyExtractor()
    artists = extractor.search_artists("Radiohead")
    first_artist = artists[0]
    artist_details = extractor.get_artist_details(first_artist['id'])
    follower_total = artist_details['followers']['total']
    artist_name = artist_details['name']
    print(f"Found artist: {artist_name} with {follower_total} followers")

Performance Notes:
    - API response time: ~200-800ms depending on query complexity
    - Rate limits: Spotify standard limits (varies by endpoint)
    - Memory usage: ~2-10MB per request depending on result size
    - Cost: Free tier available, paid tiers for higher usage
"""

import logging
import os
import time
from datetime import datetime
from typing import Any, Optional

from dotenv import load_dotenv

try:
    import sentry_sdk
except ImportError:
    sentry_sdk = None

try:
    import spotipy
    from spotipy.exceptions import SpotifyException
    from spotipy.oauth2 import SpotifyClientCredentials
except ImportError:
    spotipy = None
    SpotifyClientCredentials = None
    SpotifyException = Exception

from apps.enrichment.utils.cost_calculator import (
    APIProvider,
    CostCalculationError,
    get_global_cost_tracker,
)
from apps.shared.constants import (
    DISPLAY_NAME_TRUNCATE_25,
    DISPLAY_NAME_TRUNCATE_35,
    DISPLAY_NAME_TRUNCATE_40,
    HTTP_NOT_FOUND,
    MIN_ARGS_WITH_OPTION,
    MIN_ARGS_WITH_VALUE,
    SPOTIFY_MAX_RELATED_ARTISTS,
    SPOTIFY_MAX_SEARCH_LIMIT,
    SPOTIFY_MIN_FOLLOWERS,
    SPOTIFY_MIN_POPULARITY,
    SPOTIFY_OBSCURE_FOLLOWERS,
    SPOTIFY_OBSCURE_POPULARITY,
)

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_SEARCH_LIMIT = 20  # Maximum results per search
DEFAULT_MARKET = "US"  # Default market for searches
API_TIMEOUT_SECONDS = 30
MAX_RETRIES = 3

# Spotify API rate limits (requests per second)
SPOTIFY_RATE_LIMITS = {
    "search": 100,  # 100 requests per minute
    "artist": 100,  # 100 requests per minute
    "albums": 100,  # 100 requests per minute
    "tracks": 100,  # 100 requests per minute
    "related": 100,  # 100 requests per minute
}


class SpotifyAPIError(Exception):
    """Base exception for Spotify API related errors."""

    pass


class SpotifyConfigurationError(SpotifyAPIError):
    """Raised when Spotify API configuration is invalid."""

    pass


class SpotifyExtractor:
    """
    Spotify Web API client for music metadata and artist information extraction.

    Provides a comprehensive interface to query the Spotify Web API and retrieve
    structured music data with proper error handling and cost tracking.
    """

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        timeout: float = API_TIMEOUT_SECONDS,
    ):
        """
        Initialize Spotify extractor with API configuration.

        @param client_id: Spotify Client ID (defaults to SPOTIFY_CLIENT_ID env var)
        @type client_id: Optional[str]
        @param client_secret: Spotify Client Secret (defaults to SPOTIFY_CLIENT_SECRET env var)
        @type client_secret: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        @raises: SpotifyConfigurationError if credentials are not provided or spotipy is not installed
        """
        if spotipy is None:
            raise SpotifyConfigurationError(
                "spotipy library is required. Install with: pip install spotipy"
            )

        self.client_id = client_id or os.getenv("SPOTIFY_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("SPOTIFY_CLIENT_SECRET")
        self.timeout = timeout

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

        try:
            # Initialize Spotify client with Client Credentials flow
            client_credentials_manager = SpotifyClientCredentials(
                client_id=self.client_id, client_secret=self.client_secret
            )

            self.client = spotipy.Spotify(
                client_credentials_manager=client_credentials_manager,
                requests_timeout=timeout,
                retries=MAX_RETRIES,
            )

            # Initialize cost tracking
            self.cost_tracker = get_global_cost_tracker()

            # Test connection
            self._test_connection()

            logger.info("Spotify client initialized successfully")

        except Exception as e:
            logger.exception(f"Failed to initialize Spotify client: {e}")
            raise SpotifyConfigurationError(f"Failed to initialize Spotify client: {e}") from e

    def _test_connection(self) -> None:
        """Test Spotify API connection with a simple search."""
        try:
            # Simple test search to validate credentials
            self.client.search(q="test", type="artist", limit=1)
            logger.debug("Spotify API connection test successful")
        except Exception as e:
            logger.exception(f"Spotify API connection test failed: {e}")
            raise SpotifyConfigurationError(f"Failed to connect to Spotify API: {e}") from e

    def search_artists(
        self,
        query: str,
        limit: int = DEFAULT_SEARCH_LIMIT,
        market: str = DEFAULT_MARKET,
        *,
        include_external: bool = False,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Search for artists using text query.

        @param query: Search query string (artist name, genre, etc.)
        @type query: str
        @param limit: Maximum number of results (1-50)
        @type limit: int
        @param market: Market/country code for search results
        @type market: str
        @param include_external: Include external URLs in results
        @type include_external: bool
        @return: List of artist dictionaries with comprehensive metadata
        @rtype: List[Dict[str, Any]]
        @raises: SpotifyAPIError for API-related failures
        """
        if not query or not query.strip():
            raise SpotifyAPIError("Search query cannot be empty")

        if not (1 <= limit <= SPOTIFY_MAX_SEARCH_LIMIT):
            raise SpotifyAPIError("Search limit must be between 1 and 50")

        logger.info(
            "Searching Spotify artists", extra={"query": query, "limit": limit, "market": market}
        )

        try:
            start_time = time.time()

            # Execute artist search
            results = self.client.search(q=query, type="artist", limit=limit, market=market)

            response_time = time.time() - start_time

            # Extract artists from response
            artists = results.get("artists", {}).get("items", [])

            # Process and enrich artist data
            processed_artists = []
            for artist in artists:
                processed_artist = self._process_artist_data(
                    artist, include_external=include_external
                )
                processed_artists.append(processed_artist)

            # Calculate and track cost
            try:
                cost = self.cost_tracker.calculate_spotify_cost(operation="search", requests=1)

                self.cost_tracker.track_api_call(
                    provider=APIProvider.SPOTIFY,
                    cost=cost,
                    metadata={
                        "operation": "search_artists",
                        "query": query[:100],  # Truncate for privacy
                        "limit": limit,
                        "market": market,
                        "results_count": len(processed_artists),
                    },
                    duration_ms=response_time * 1000,
                    success=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

                logger.info(f"Artist search completed (cost: ${cost:.6f}, {response_time:.2f}s)")

            except (CostCalculationError, AttributeError) as e:
                logger.warning(f"Failed to calculate Spotify search cost: {e}")

            logger.info(
                "Spotify artist search completed",
                extra={
                    "query": query,
                    "results_count": len(processed_artists),
                    "response_time_ms": int(response_time * 1000),
                },
            )

            return processed_artists

        except SpotifyException as e:
            logger.error(
                "Spotify API search failed",
                extra={
                    "query": query,
                    "error_code": getattr(e, "http_status", "unknown"),
                    "error_message": str(e),
                },
            )
            raise SpotifyAPIError(f"Failed to search artists: {e}") from e

        except Exception as e:
            logger.exception(
                "Unexpected error during artist search",
                extra={"query": query, "error_type": type(e).__name__},
            )
            raise SpotifyAPIError(f"Unexpected error during artist search: {e}") from e

    def get_artist_details(
        self,
        artist_id: str,
        *,
        include_albums: bool = True,
        include_top_tracks: bool = True,
        include_related_artists: bool = True,
        market: str = DEFAULT_MARKET,
        max_albums: int = 3,
        max_tracks: int = 32,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Get comprehensive details for a specific artist.

        @param artist_id: Spotify artist ID
        @type artist_id: str
        @param include_albums: Include artist's albums in response
        @type include_albums: bool
        @param include_top_tracks: Include artist's top tracks in response
        @type include_top_tracks: bool
        @param include_related_artists: Include related artists in response
        @type include_related_artists: bool
        @param market: Market/country code for market-specific data
        @type market: str
        @param max_albums: Maximum number of albums to return
        @type max_albums: int
        @param max_tracks: Maximum number of tracks to return
        @type max_tracks: int
        @return: Comprehensive artist information dictionary
        @rtype: Dict[str, Any]
        @raises: SpotifyAPIError for API-related failures
        """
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

        try:
            start_time = time.time()
            api_calls = 0

            # Get basic artist information
            artist = self.client.artist(artist_id)
            api_calls += 1

            # Process basic artist data
            artist_details = self._process_artist_data(artist, include_external=True)

            # Add comprehensive metadata
            artist_details.update(
                {
                    "extraction_metadata": {
                        "timestamp": self._get_current_timestamp(),
                        "market": market,
                        "include_albums": include_albums,
                        "include_top_tracks": include_top_tracks,
                        "include_related_artists": include_related_artists,
                        "max_albums": max_albums,
                        "max_tracks": max_tracks,
                    }
                }
            )

            # Get albums if requested
            if include_albums:
                try:
                    albums_data = self.get_artist_albums(artist_id, market=market, limit=max_albums)
                    artist_details["albums"] = albums_data
                    api_calls += 1
                except Exception as e:
                    logger.warning(f"Failed to fetch albums for artist {artist_id}: {e}")
                    artist_details["albums"] = {"error": str(e), "items": []}

            # Get top tracks if requested
            if include_top_tracks:
                try:
                    top_tracks = self.get_artist_top_tracks(
                        artist_id, market=market, limit=max_tracks
                    )
                    artist_details["top_tracks"] = top_tracks
                    api_calls += 1
                except Exception as e:
                    logger.warning(f"Failed to fetch top tracks for artist {artist_id}: {e}")
                    artist_details["top_tracks"] = {"error": str(e), "tracks": []}

            # Get related artists if requested
            if include_related_artists:
                try:
                    related_artists = self.get_related_artists(artist_id)
                    artist_details["related_artists"] = related_artists
                    api_calls += 1
                except SpotifyAPIError as e:
                    # Handle SpotifyAPIError specifically
                    logger.warning(f"Failed to fetch related artists for artist {artist_id}: {e}")
                    artist_details["related_artists"] = {
                        "error": str(e),
                        "artists": [],
                        "error_type": "SpotifyAPIError",
                    }
                    api_calls += 1  # Still count as an API call even if failed
                except Exception as e:
                    # Handle other exceptions gracefully
                    logger.warning(f"Failed to fetch related artists for artist {artist_id}: {e}")
                    artist_details["related_artists"] = {
                        "error": str(e),
                        "artists": [],
                        "error_type": "GeneralException",
                    }

            response_time = time.time() - start_time

            # Calculate and track cost
            try:
                cost = self.cost_tracker.calculate_spotify_cost(
                    operation="artist_details", requests=api_calls
                )

                self.cost_tracker.track_api_call(
                    provider=APIProvider.SPOTIFY,
                    cost=cost,
                    metadata={
                        "operation": "get_artist_details",
                        "artist_id": artist_id,
                        "api_calls": api_calls,
                        "market": market,
                        "artist_name": artist_details.get("name", "unknown"),
                    },
                    duration_ms=response_time * 1000,
                    success=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

                logger.info(
                    f"Artist details extraction completed (cost: ${cost:.6f}, {response_time:.2f}s)"
                )

            except (CostCalculationError, AttributeError) as e:
                logger.warning(f"Failed to calculate Spotify cost: {e}")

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

        except SpotifyException as e:
            logger.error(
                "Spotify API artist details failed",
                extra={
                    "artist_id": artist_id,
                    "error_code": getattr(e, "http_status", "unknown"),
                    "error_message": str(e),
                },
            )
            raise SpotifyAPIError(f"Failed to get artist details: {e}") from e

        except Exception as e:
            logger.exception(
                "Unexpected error during artist details extraction",
                extra={"artist_id": artist_id, "error_type": type(e).__name__},
            )
            raise SpotifyAPIError(f"Unexpected error during artist details extraction: {e}") from e

    def get_artist_albums(
        self,
        artist_id: str,
        album_type: str = "album,single,appears_on,compilation",
        market: str = DEFAULT_MARKET,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """
        Get albums for a specific artist.

        @param artist_id: Spotify artist ID
        @type artist_id: str
        @param album_type: Album types to include (album, single, appears_on, compilation)
        @type album_type: str
        @param market: Market/country code
        @type market: str
        @param limit: Number of albums to return (1-50)
        @type limit: int
        @param offset: Index offset for pagination
        @type offset: int
        @return: Albums data with metadata
        @rtype: Dict[str, Any]
        @raises: SpotifyAPIError for API-related failures
        """
        try:
            logger.debug(f"Fetching albums for artist {artist_id}")

            albums_response = self.client.artist_albums(
                artist_id=artist_id,
                album_type=album_type,
                country=market,
                limit=limit,
                offset=offset,
            )

            # Process albums data
            albums = []
            for album in albums_response.get("items", []):
                album_id = album.get("id")
                album_external_urls = album.get("external_urls", {})
                album_web_url = album_external_urls.get("spotify", "")

                # Generate embed URLs for albums
                album_embed_urls = self._generate_embed_urls(album_id, "album", album_web_url)

                processed_album = {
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
                albums.append(processed_album)

            return {
                "total": albums_response.get("total", 0),
                "limit": albums_response.get("limit", limit),
                "offset": albums_response.get("offset", offset),
                "items": albums,
                "metadata": {
                    "album_type": album_type,
                    "market": market,
                    "extraction_timestamp": self._get_current_timestamp(),
                },
            }

        except SpotifyException as e:
            raise SpotifyAPIError(f"Failed to get artist albums: {e}") from e

    def get_artist_top_tracks(
        self, artist_id: str, market: str = DEFAULT_MARKET, limit: int = 10
    ) -> dict[str, Any]:
        """
        Get top tracks for a specific artist.

        @param artist_id: Spotify artist ID
        @type artist_id: str
        @param market: Market/country code
        @type market: str
        @param limit: Maximum number of tracks to return
        @type limit: int
        @return: Top tracks data with metadata
        @rtype: Dict[str, Any]
        @raises: SpotifyAPIError for API-related failures
        """
        try:
            logger.debug(f"Fetching top tracks for artist {artist_id}")

            top_tracks_response = self.client.artist_top_tracks(artist_id=artist_id, country=market)

            # Process tracks data (limit to specified number)
            tracks = []
            for track in top_tracks_response.get("tracks", [])[:limit]:
                track_id = track.get("id")
                track_external_urls = track.get("external_urls", {})
                track_web_url = track_external_urls.get("spotify", "")

                # Generate embed URLs for tracks
                track_embed_urls = self._generate_embed_urls(track_id, "track", track_web_url)

                processed_track = {
                    "id": track_id,
                    "name": track.get("name"),
                    "popularity": track.get("popularity"),
                    "duration_ms": track.get("duration_ms"),
                    "explicit": track.get("explicit"),
                    "preview_url": track.get("preview_url"),
                    "track_number": track.get("track_number"),
                    "external_urls": track_external_urls,
                    "embed_urls": track_embed_urls,
                    "album": {
                        "id": track.get("album", {}).get("id"),
                        "name": track.get("album", {}).get("name"),
                        "release_date": track.get("album", {}).get("release_date"),
                        "external_urls": track.get("album", {}).get("external_urls", {}),
                        "embed_urls": self._generate_embed_urls(
                            track.get("album", {}).get("id", ""),
                            "album",
                            track.get("album", {}).get("external_urls", {}).get("spotify", ""),
                        )
                        if track.get("album")
                        else {},
                    }
                    if track.get("album")
                    else {},
                    "uri": track.get("uri"),
                }
                tracks.append(processed_track)

            return {
                "tracks": tracks,
                "market": market,
                "metadata": {
                    "extraction_timestamp": self._get_current_timestamp(),
                    "tracks_count": len(tracks),
                },
            }

        except SpotifyException as e:
            raise SpotifyAPIError(f"Failed to get related artists: {e}") from e

    def get_related_artists(self, artist_id: str) -> dict[str, Any]:
        """
        Get artists related to a specific artist using recommendations API.

        @param artist_id: Spotify artist ID
        @type artist_id: str
        @return: Related artists data with metadata
        @rtype: Dict[str, Any]
        @raises: SpotifyAPIError for API-related failures
        """
        try:
            logger.debug(f"Fetching related artists for artist {artist_id} using recommendations")

            # First validate that the artist exists by getting basic info
            try:
                artist_info = self.client.artist(artist_id)
                logger.debug(f"Artist {artist_id} validated: {artist_info.get('name', 'Unknown')}")

                # Check if artist has sufficient data for recommendations
                popularity = artist_info.get("popularity", 0)
                followers = artist_info.get("followers", {}).get("total", 0)

                # Skip recommendations for very obscure artists (less than 100 followers or popularity < 10)
                if followers < SPOTIFY_OBSCURE_FOLLOWERS or popularity < SPOTIFY_OBSCURE_POPULARITY:
                    logger.info(
                        f"Artist {artist_id} too obscure for recommendations (popularity: {popularity}, followers: {followers})"
                    )
                    return {
                        "artists": [],
                        "count": 0,
                        "metadata": {
                            "extraction_timestamp": self._get_current_timestamp(),
                            "error": "Artist too obscure for recommendations",
                            "popularity": popularity,
                            "followers": followers,
                            "method": "insufficient_data",
                        },
                    }

            except Exception as e:
                logger.warning(f"Artist {artist_id} not found or not accessible: {e}")
                return {
                    "artists": [],
                    "count": 0,
                    "metadata": {
                        "extraction_timestamp": self._get_current_timestamp(),
                        "error": f"Artist not found: {e}",
                    },
                }

            # Use recommendations API to get tracks by this artist, then extract artists from those tracks
            # Note: This might fail for less popular artists or those without sufficient data
            try:
                recommendations_response = self.client.recommendations(
                    seed_artists=[artist_id], limit=20
                )
            except SpotifyException as rec_e:
                # Suppress 404 errors from recommendations API only - this is called AFTER we've
                # already found artists, so 404s mean insufficient data for recommendations (expected)
                http_status = getattr(rec_e, "http_status", None)
                if http_status == HTTP_NOT_FOUND:
                    if sentry_sdk:
                        with sentry_sdk.configure_scope() as scope:
                            scope.set_tag("spotify_404_expected", "true")
                            scope.level = "info"  # Downgrade to info level
                    logger.info(
                        f"Recommendations API returned 404 for artist {artist_id} (insufficient data for recommendations, will use fallback): {rec_e}"
                    )
                else:
                    logger.info(f"Recommendations API failed for artist {artist_id}: {rec_e}")
            except Exception as rec_e:
                logger.info(f"Recommendations API failed for artist {artist_id}: {rec_e}")
                # Try to get top tracks and extract artists from there
                try:
                    top_tracks = self.client.artist_top_tracks(artist_id)
                    # Extract artists from top tracks
                    seen_artists = set()
                    related_artists = []

                    for track in top_tracks.get("tracks", [])[:20]:  # Limit to 20 tracks
                        track_artist = track.get("artists", [{}])[0]
                        artist_id_from_track = track_artist.get("id")

                        if (
                            artist_id_from_track
                            and artist_id_from_track != artist_id
                            and artist_id_from_track not in seen_artists
                        ):
                            seen_artists.add(artist_id_from_track)

                            try:
                                artist_details = self.client.artist(artist_id_from_track)
                                processed_artist = self._process_artist_data(
                                    artist_details, include_external=False
                                )
                                related_artists.append(processed_artist)

                                if len(related_artists) >= SPOTIFY_MAX_RELATED_ARTISTS:
                                    break
                            except Exception as track_e:
                                logger.debug(
                                    f"Failed to get details for artist {artist_id_from_track}: {track_e}"
                                )
                                continue

                    if related_artists:
                        return {
                            "artists": related_artists,
                            "count": len(related_artists),
                            "metadata": {
                                "extraction_timestamp": self._get_current_timestamp(),
                                "method": "top_tracks_fallback",
                                "note": "Used top tracks fallback due to recommendations API failure",
                            },
                        }
                    else:
                        # Both methods failed - return empty result instead of raising
                        logger.info(
                            f"Both recommendations and top tracks failed for artist {artist_id}: {rec_e}"
                        )
                        return {
                            "artists": [],
                            "count": 0,
                            "metadata": {
                                "extraction_timestamp": self._get_current_timestamp(),
                                "error": f"Both recommendations and top tracks failed: {rec_e}",
                                "method": "complete_failure",
                                "note": "Artist may be too new or have insufficient data",
                            },
                        }

                except Exception as fallback_e:
                    # This is expected for artists without sufficient data - not a bug
                    logger.info(
                        f"Artist {artist_id} lacks sufficient data for recommendations (expected for some artists): {fallback_e}"
                    )
                    return {
                        "artists": [],
                        "count": 0,
                        "metadata": {
                            "extraction_timestamp": self._get_current_timestamp(),
                            "error": f"Artist lacks sufficient data for recommendations: {fallback_e}",
                            "method": "insufficient_data",
                            "note": "Some artists don't have enough listening data for Spotify recommendations",
                        },
                    }

            # Extract unique artists from the recommended tracks
            seen_artists = set()
            related_artists = []

            for track in recommendations_response.get("tracks", []):
                # Get the main artist for this track
                track_artist = track.get("artists", [{}])[0]
                artist_id_from_track = track_artist.get("id")

                if (
                    artist_id_from_track
                    and artist_id_from_track != artist_id
                    and artist_id_from_track not in seen_artists
                ):
                    seen_artists.add(artist_id_from_track)

                    # Get detailed artist information
                    try:
                        artist_details = self.client.artist(artist_id_from_track)
                        processed_artist = self._process_artist_data(
                            artist_details, include_external=False
                        )
                        related_artists.append(processed_artist)

                        # Limit to 5 related artists to avoid too many API calls
                        if len(related_artists) >= SPOTIFY_MAX_RELATED_ARTISTS:
                            break
                    except Exception as e:
                        logger.debug(
                            f"Failed to get details for artist {artist_id_from_track}: {e}"
                        )
                        continue

            return {
                "artists": related_artists,
                "count": len(related_artists),
                "metadata": {"extraction_timestamp": self._get_current_timestamp()},
            }

        except SpotifyException as e:
            raise SpotifyAPIError(f"Failed to get related artists: {e}") from e

    def _process_artist_data(
        self, artist: dict[str, Any], *, include_external: bool = False
    ) -> dict[str, Any]:
        """
        Process and standardize artist data from Spotify API response.

        @param artist: Raw artist data from Spotify API
        @param include_external: Whether to include external URLs and detailed metadata
        @return: Processed artist data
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

            # Generate embed URLs for webpage integration
            artist_id = artist.get("id", "")
            embed_urls = self._generate_embed_urls(artist_id, "artist", spotify_web_url)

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
                        "extraction_timestamp": self._get_current_timestamp(),
                    },
                }
            )

        return processed

    def is_spotify_profile_valid(self, spotify_data: dict[str, Any]) -> bool:
        """
        Check if Spotify profile has meaningful content.

        A profile is considered valid if it has:
        - At least one top track, OR
        - At least one album, OR
        - At least 10 followers AND popularity >= 5

        @param spotify_data: Spotify artist data dictionary
        @type spotify_data: dict[str, Any]
        @return: True if profile has meaningful content
        @rtype: bool
        """
        if not spotify_data:
            return False

        # Check for top tracks
        top_tracks = spotify_data.get("top_tracks", [])
        if isinstance(top_tracks, list) and len(top_tracks) > 0:
            return True
        if isinstance(top_tracks, dict):
            # Handle case where top_tracks is a dict with 'tracks' key
            tracks = top_tracks.get("tracks", [])
            if isinstance(tracks, list) and len(tracks) > 0:
                return True

        # Check for albums
        albums = spotify_data.get("albums", [])
        if isinstance(albums, list) and len(albums) > 0:
            return True
        if isinstance(albums, dict):
            # Handle case where albums is a dict with 'items' key
            items = albums.get("items", [])
            if isinstance(items, list) and len(items) > 0:
                return True

        # Check followers and popularity
        followers = spotify_data.get("followers", 0)
        if isinstance(followers, dict):
            followers = followers.get("total", 0)
        popularity = spotify_data.get("popularity", 0)

        return bool(followers >= SPOTIFY_MIN_FOLLOWERS and popularity >= SPOTIFY_MIN_POPULARITY)

    def _generate_embed_urls(
        self, spotify_id: str, entity_type: str, web_url: str = ""
    ) -> dict[str, str]:
        """
        Generate embeddable URLs for Spotify entities.

        @param spotify_id: Spotify entity ID (artist, track, or album)
        @type spotify_id: str
        @param entity_type: Type of entity ("artist", "track", or "album")
        @type entity_type: str
        @param web_url: Original Spotify web URL (optional, will extract ID if not provided)
        @type web_url: str
        @return: Dictionary of embed URLs
        @rtype: Dict[str, str]
        """
        if not spotify_id and not web_url:
            return {}

        # Extract ID from web URL if not provided directly
        if not spotify_id and web_url:
            # Extract ID from URLs like https://open.spotify.com/artist/12345
            try:
                if "/artist/" in web_url:
                    spotify_id = web_url.split("/artist/")[1].split("?")[0]
                    entity_type = "artist"
                elif "/track/" in web_url:
                    spotify_id = web_url.split("/track/")[1].split("?")[0]
                    entity_type = "track"
                elif "/album/" in web_url:
                    spotify_id = web_url.split("/album/")[1].split("?")[0]
                    entity_type = "album"
            except (IndexError, AttributeError):
                return {}

        if not spotify_id:
            return {}

        embed_urls = {
            "spotify_web": web_url or f"https://open.spotify.com/{entity_type}/{spotify_id}",
            "spotify_uri": f"spotify:{entity_type}:{spotify_id}",
        }

        # Generate embed URLs for webpage integration
        if entity_type == "artist":
            embed_urls["spotify_embed"] = f"https://open.spotify.com/embed/artist/{spotify_id}"
            embed_urls["spotify_embed_radio"] = (
                f"https://open.spotify.com/embed/artist/{spotify_id}?utm_source=generator&theme=0"
            )
        elif entity_type == "track":
            embed_urls["spotify_embed"] = f"https://open.spotify.com/embed/track/{spotify_id}"
            embed_urls["spotify_embed_compact"] = (
                f"https://open.spotify.com/embed/track/{spotify_id}?utm_source=generator&theme=0&size=compact"
            )
        elif entity_type == "album":
            embed_urls["spotify_embed"] = f"https://open.spotify.com/embed/album/{spotify_id}"
            embed_urls["spotify_embed_compact"] = (
                f"https://open.spotify.com/embed/album/{spotify_id}?utm_source=generator&theme=0&size=compact"
            )

        return embed_urls

    def _get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format."""
        return datetime.now().isoformat()

    def search_venues_by_artist(
        self, artist_name: str, location: Optional[str] = None
    ) -> dict[str, Any]:
        """
        Search for venues associated with an artist (using external data sources).

        Note: Spotify API doesn't provide venue information directly. This method
        provides a framework for integrating with external venue/concert APIs.

        @param artist_name: Name of the artist to search venues for
        @type artist_name: str
        @param location: Optional location filter
        @type location: Optional[str]
        @return: Venue information and integration suggestions
        @rtype: Dict[str, Any]
        """
        logger.info(f"Venue search requested for artist: {artist_name}")

        # Since Spotify doesn't provide venue data, return suggestions for integration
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
                "timestamp": self._get_current_timestamp(),
                "note": "Spotify API does not provide venue information directly",
            },
        }


def display_rich_artist_results(artist_data: dict[str, Any]) -> None:
    """
    Display comprehensive artist results using rich formatting.

    @param artist_data: Artist information dictionary
    """

    from apps.enrichment.utils.rich_utils import get_console

    console = get_console()
    if not console:
        # Fallback to simple display
        print(f"\nArtist: {artist_data.get('name', 'Unknown')}")
        print(f"Popularity: {artist_data.get('popularity', 0)}/100")
        print(f"Followers: {artist_data.get('followers', {}).get('total', 0):,}")
        print(f"Genres: {', '.join(artist_data.get('genres', []))}")
        return

    # Rich display
    from rich.panel import Panel
    from rich.table import Table

    name = artist_data.get("name", "Unknown Artist")
    popularity = artist_data.get("popularity", 0)
    followers = artist_data.get("followers", {}).get("total", 0)
    genres = artist_data.get("genres", [])

    # Main artist panel
    embed_urls = artist_data.get("embed_urls", {})
    artist_text = (
        f"🎵 [bold]Name:[/bold] {name}\n"
        f"📈 [bold]Popularity:[/bold] {popularity}/100\n"
        f"👥 [bold]Followers:[/bold] {followers:,}\n"
        f"🎼 [bold]Genres:[/bold] {', '.join(genres) if genres else 'No genres listed'}\n"
        f"🔗 [bold]Spotify URL:[/bold] {artist_data.get('external_urls', {}).get('spotify', 'N/A')}\n"
        f"📺 [bold]Embed URL:[/bold] {embed_urls.get('spotify_embed', 'N/A')}"
    )

    console.print(Panel(artist_text, title="🎤 Artist Information", border_style="green"))

    # Albums table if available
    if artist_data.get("albums") and artist_data["albums"].get("items"):
        albums_table = Table(title="💿 Albums", show_header=True, header_style="bold magenta")
        albums_table.add_column("Name", style="bold", min_width=20)
        albums_table.add_column("Type", style="cyan", width=12)
        albums_table.add_column("Release Date", width=12)
        albums_table.add_column("Tracks", justify="right", width=8)

        for album in artist_data["albums"]["items"][:10]:  # Show top 10
            albums_table.add_row(
                album.get("name", "")[:DISPLAY_NAME_TRUNCATE_40] + "..."
                if len(album.get("name", "")) > DISPLAY_NAME_TRUNCATE_40
                else album.get("name", ""),
                album.get("album_type", "").title(),
                album.get("release_date", "")[:10],  # YYYY-MM-DD format
                str(album.get("total_tracks", 0)),
            )

        console.print(albums_table)

    # Top tracks table if available
    if artist_data.get("top_tracks") and artist_data["top_tracks"].get("tracks"):
        tracks_table = Table(title="🔥 Top Tracks", show_header=True, header_style="bold yellow")
        tracks_table.add_column("#", style="dim", width=3)
        tracks_table.add_column("Track Name", style="bold", min_width=25)
        tracks_table.add_column("Album", style="cyan", min_width=20)
        tracks_table.add_column("Popularity", justify="right", width=10)
        tracks_table.add_column("Duration", justify="right", width=8)
        tracks_table.add_column("Embed", justify="center", width=6)

        for i, track in enumerate(artist_data["top_tracks"]["tracks"][:10], 1):
            duration_ms = track.get("duration_ms", 0)
            duration_str = f"{duration_ms // 60000}:{(duration_ms % 60000) // 1000:02d}"

            # Add embed info
            embed_info = "✓" if track.get("embed_urls", {}).get("spotify_embed") else "✗"

            tracks_table.add_row(
                str(i),
                track.get("name", "")[:DISPLAY_NAME_TRUNCATE_35] + "..."
                if len(track.get("name", "")) > DISPLAY_NAME_TRUNCATE_35
                else track.get("name", ""),
                track.get("album", {}).get("name", "")[:DISPLAY_NAME_TRUNCATE_25] + "..."
                if len(track.get("album", {}).get("name", "")) > DISPLAY_NAME_TRUNCATE_25
                else track.get("album", {}).get("name", ""),
                f"{track.get('popularity', 0)}/100",
                duration_str,
                embed_info,
            )

        console.print(tracks_table)

    # Related artists if available
    if artist_data.get("related_artists") and artist_data["related_artists"].get("artists"):
        related_text = "\n".join(
            [
                f"🎭 {artist.get('name', 'Unknown')} (Popularity: {artist.get('popularity', 0)}/100)"
                for artist in artist_data["related_artists"]["artists"][:5]
            ]
        )
        console.print(Panel(related_text, title="🤝 Related Artists", border_style="blue"))


def main():
    """
    Command-line interface for Spotify extractor.

    Usage: python spotify_extractor.py [artist_name]
           python spotify_extractor.py --search [query]
           python spotify_extractor.py --artist-id [spotify_id]
    """
    import sys

    try:
        from apps.enrichment.utils.rich_utils import setup_rich_logging

        setup_rich_logging()
    except ImportError:
        logging.basicConfig(level=logging.INFO)

    try:
        extractor = SpotifyExtractor()

        # Parse command line arguments
        if len(sys.argv) < MIN_ARGS_WITH_OPTION:
            print("Usage: python spotify_extractor.py [artist_name]")
            print("       python spotify_extractor.py --search [query]")
            print("       python spotify_extractor.py --artist-id [spotify_id]")
            return

        if sys.argv[1] == "--search":
            if len(sys.argv) < MIN_ARGS_WITH_VALUE:
                print("Error: Search query required")
                return

            query = " ".join(sys.argv[2:])
            print(f"\n🔍 Searching for artists: {query}")

            artists = extractor.search_artists(query, limit=10)

            if not artists:
                print("No artists found.")
                return

            print(f"\nFound {len(artists)} artists:")
            for i, artist in enumerate(artists, 1):
                print(
                    f"{i}. {artist['name']} (Popularity: {artist['popularity']}/100, Followers: {artist['followers'].get('total', 0):,})"
                )

        elif sys.argv[1] == "--artist-id":
            if len(sys.argv) < MIN_ARGS_WITH_VALUE:
                print("Error: Artist ID required")
                return

            artist_id = sys.argv[2]
            print(f"\n📋 Getting detailed information for artist ID: {artist_id}")

            artist_details = extractor.get_artist_details(artist_id)
            display_rich_artist_results(artist_details)

        else:
            # Default: search for artist and show details of first result
            artist_name = " ".join(sys.argv[1:])
            print(f"\n🎵 Searching for artist: {artist_name}")

            artists = extractor.search_artists(artist_name, limit=5)

            if not artists:
                print("No artists found.")
                return

            # Get detailed information for the first result
            top_artist = artists[0]
            print(f"\n📋 Getting detailed information for: {top_artist['name']}")

            artist_details = extractor.get_artist_details(top_artist["id"])
            display_rich_artist_results(artist_details)

    except SpotifyConfigurationError as e:
        print(f"Configuration Error: {e}")
        print("Please ensure SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET are set in your .env file")
        sys.exit(1)
    except SpotifyAPIError as e:
        print(f"API Error: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nSearch cancelled by user")
        sys.exit(0)
    except Exception as e:
        print(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
