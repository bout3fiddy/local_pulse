"""
SoundCloud API Extractor - Music Metadata and Artist Information Retrieval

Purpose:
    Standalone utility for querying the SoundCloud API to retrieve comprehensive
    artist information, track metadata, and related musical data.
    Provides a simple interface for music research tasks with extensive error
    handling and response validation. Designed to complement Spotify extractor
    for obscure artists not available on Spotify.

Critical Components:
    - SoundCloudExtractor: Main class handling API communication and response processing
    - search_artists(): Primary method for artist discovery and search
    - get_artist_details(): Comprehensive artist information extraction
    - _process_artist_data(): Standardize response format to match Spotify structure
    - Response validation and error handling for network and API failures
    - Environment-based configuration using python-dotenv

Navigation Guide:
    1. Start with SoundCloudExtractor.search_artists() for artist discovery
    2. Use get_artist_details() for comprehensive artist information
    3. Configuration loaded from .env file (SOUNDCLOUD_CLIENT_ID, SOUNDCLOUD_CLIENT_SECRET required)
    4. Error handling in _handle_api_error() for different failure modes
    5. Response structure documented in method docstrings

Design Decisions:
    - Simple functional approach over complex OOP patterns
    - Synchronous API calls for simplicity (async not required for this use case)
    - Comprehensive logging for debugging and monitoring
    - Graceful error handling with informative error messages
    - Environment-based configuration for security
    - Lightweight core with optional Rich display via utilities
    - Response format mirrors Spotify extractor for unified processing

Dependencies:
    - Used by: Music research agents, artist enrichment workflows
    - Depends on: requests, python-dotenv, logging
    - External: SoundCloud API (requires Client ID and Client Secret)

Example Usage:
    from apps.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor

    extractor = SoundCloudExtractor()
    artists = extractor.search_artists("DJ Dab")
    first_artist = artists[0]
    artist_details = extractor.get_artist_details(first_artist['id'])
    follower_total = artist_details['followers']['total']
    artist_name = artist_details['name']
    print(f"Found artist: {artist_name} with {follower_total} followers")

Performance Notes:
    - API response time: ~300-1000ms depending on query complexity
    - Rate limits: SoundCloud standard limits (varies by endpoint)
    - Memory usage: ~2-10MB per request depending on result size
    - Cost: Free tier available
"""

import logging
import os
import time
from datetime import datetime
from typing import Any, Optional

import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_SEARCH_LIMIT = 20  # Maximum results per search
API_TIMEOUT_SECONDS = 30
MAX_RETRIES = 3
SOUNDCLOUD_API_BASE_URL = "https://api.soundcloud.com"
SOUNDCLOUD_AUTH_URL = "https://api.soundcloud.com/oauth2/token"


class SoundCloudAPIError(Exception):
    """Base exception for SoundCloud API related errors."""
    pass


class SoundCloudConfigurationError(SoundCloudAPIError):
    """Raised when SoundCloud API configuration is invalid."""
    pass


class SoundCloudExtractor:
    """
    SoundCloud API client for music metadata and artist information extraction.

    Provides a comprehensive interface to query the SoundCloud API and retrieve
    structured music data with proper error handling.
    """

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        timeout: float = API_TIMEOUT_SECONDS
    ):
        """
        Initialize SoundCloud extractor with API configuration.

        @param client_id: SoundCloud Client ID (defaults to SOUNDCLOUD_CLIENT_ID env var)
        @type client_id: Optional[str]
        @param client_secret: SoundCloud Client Secret (defaults to SOUNDCLOUD_CLIENT_SECRET env var)
        @type client_secret: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        @raises: SoundCloudConfigurationError if credentials are not provided
        """
        self.client_id = client_id or os.getenv("SOUNDCLOUD_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("SOUNDCLOUD_CLIENT_SECRET")
        self.timeout = timeout
        self.access_token: Optional[str] = None
        self.token_expires_at: Optional[float] = None

        if not self.client_id:
            raise SoundCloudConfigurationError(
                "SoundCloud Client ID is required. Set SOUNDCLOUD_CLIENT_ID environment variable "
                "or pass client_id parameter."
            )

        if not self.client_secret:
            raise SoundCloudConfigurationError(
                "SoundCloud Client Secret is required. Set SOUNDCLOUD_CLIENT_SECRET environment variable "
                "or pass client_secret parameter."
            )

        try:
            # Initialize session
            self.session = requests.Session()
            
            # Get access token
            self._get_access_token()
            
            # Test connection
            self._test_connection()

            logger.info("SoundCloud client initialized successfully")

        except Exception as e:
            logger.exception(f"Failed to initialize SoundCloud client: {e}")
            raise SoundCloudConfigurationError(f"Failed to initialize SoundCloud client: {e}") from e

    def _get_access_token(self) -> None:
        """
        Get OAuth2 access token using client credentials flow.
        
        @raises: SoundCloudAPIError if token acquisition fails
        """
        # Check if we have a valid token
        if self.access_token and self.token_expires_at:
            if time.time() < self.token_expires_at - 60:  # Refresh 60s before expiry
                logger.debug("Using existing access token")
                return

        try:
            logger.debug("Requesting SoundCloud access token")
            
            response = requests.post(
                SOUNDCLOUD_AUTH_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret
                },
                timeout=self.timeout
            )

            if response.status_code != 200:
                error_msg = f"Failed to get access token: {response.status_code} - {response.text}"
                logger.error(error_msg)
                raise SoundCloudAPIError(error_msg)

            token_data = response.json()
            self.access_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 3600)  # Default 1 hour
            
            if not self.access_token:
                raise SoundCloudAPIError("Access token not found in response")

            # Set expiration time (subtract 60 seconds for safety)
            self.token_expires_at = time.time() + expires_in - 60
            
            logger.debug("Successfully obtained SoundCloud access token")

        except requests.RequestException as e:
            logger.exception(f"Network error getting access token: {e}")
            raise SoundCloudAPIError(f"Failed to get access token: {e}") from e
        except Exception as e:
            logger.exception(f"Unexpected error getting access token: {e}")
            raise SoundCloudAPIError(f"Failed to get access token: {e}") from e

    def _make_request(
        self,
        endpoint: str,
        params: Optional[dict[str, Any]] = None,
        retries: int = MAX_RETRIES
    ) -> dict[str, Any]:
        """
        Make authenticated API request to SoundCloud API.

        @param endpoint: API endpoint path (without base URL)
        @type endpoint: str
        @param params: Query parameters
        @type params: Optional[dict[str, Any]]
        @param retries: Number of retry attempts
        @type retries: int
        @return: JSON response data
        @rtype: dict[str, Any]
        @raises: SoundCloudAPIError for API-related failures
        """
        # Ensure we have a valid token
        self._get_access_token()

        url = f"{SOUNDCLOUD_API_BASE_URL}{endpoint}"
        
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json"
        }

        for attempt in range(retries + 1):
            try:
                response = self.session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=self.timeout
                )

                # Handle rate limiting
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", 60))
                    if attempt < retries:
                        logger.warning(f"Rate limited. Retrying after {retry_after}s")
                        time.sleep(retry_after)
                        continue
                    else:
                        raise SoundCloudAPIError("Rate limit exceeded")

                # Handle token expiration
                if response.status_code == 401:
                    logger.debug("Token expired, refreshing...")
                    self.access_token = None
                    self._get_access_token()
                    headers["Authorization"] = f"Bearer {self.access_token}"
                    
                    if attempt < retries:
                        continue
                    else:
                        raise SoundCloudAPIError("Authentication failed")

                response.raise_for_status()
                return response.json()

            except requests.RequestException as e:
                if attempt < retries:
                    logger.warning(f"Request failed (attempt {attempt + 1}/{retries + 1}): {e}")
                    time.sleep(2 ** attempt)  # Exponential backoff
                    continue
                else:
                    logger.exception(f"Request failed after {retries + 1} attempts: {e}")
                    raise SoundCloudAPIError(f"API request failed: {e}") from e

        raise SoundCloudAPIError("Request failed after all retries")

    def _test_connection(self) -> None:
        """Test SoundCloud API connection with a simple search."""
        try:
            # Simple test search to validate credentials
            self._make_request("/users", params={"q": "test", "limit": 1})
            logger.debug("SoundCloud API connection test successful")
        except Exception as e:
            logger.exception(f"SoundCloud API connection test failed: {e}")
            raise SoundCloudConfigurationError(f"Failed to connect to SoundCloud API: {e}") from e

    def search_artists(
        self,
        query: str,
        limit: int = DEFAULT_SEARCH_LIMIT,
        include_external: bool = False
    ) -> list[dict[str, Any]]:
        """
        Search for artists/users using text query.

        @param query: Search query string (artist name, etc.)
        @type query: str
        @param limit: Maximum number of results (1-200)
        @type limit: int
        @param include_external: Include external URLs in results
        @type include_external: bool
        @return: List of artist dictionaries with comprehensive metadata
        @rtype: List[Dict[str, Any]]
        @raises: SoundCloudAPIError for API-related failures
        """
        if not query or not query.strip():
            raise SoundCloudAPIError("Search query cannot be empty")

        if not (1 <= limit <= 200):
            raise SoundCloudAPIError("Search limit must be between 1 and 200")

        logger.info(
            "Searching SoundCloud artists",
            extra={
                "query": query,
                "limit": limit
            }
        )

        try:
            start_time = time.time()

            # Execute user/artist search
            # SoundCloud API uses /users endpoint for artist search
            results = self._make_request(
                "/users",
                params={
                    "q": query,
                    "limit": min(limit, 200)  # API limit is 200
                }
            )

            response_time = time.time() - start_time

            # Extract users from response (SoundCloud returns array directly)
            users = results if isinstance(results, list) else results.get("collection", [])

            # Process and enrich artist data
            processed_artists = []
            for user in users[:limit]:
                # Filter for artists (users with tracks)
                if user.get("kind") == "user" and user.get("track_count", 0) > 0:
                    processed_artist = self._process_artist_data(user, include_external)
                    processed_artists.append(processed_artist)

            logger.info(
                "SoundCloud artist search completed",
                extra={
                    "query": query,
                    "results_count": len(processed_artists),
                    "response_time_ms": int(response_time * 1000)
                }
            )

            return processed_artists

        except SoundCloudAPIError:
            raise
        except Exception as e:
            logger.exception(
                "Unexpected error during artist search",
                extra={
                    "query": query,
                    "error_type": type(e).__name__
                }
            )
            raise SoundCloudAPIError(f"Unexpected error during artist search: {e}") from e

    def get_artist_details(
        self,
        artist_id: str,
        include_tracks: bool = True,
        max_tracks: int = 10
    ) -> dict[str, Any]:
        """
        Get comprehensive details for a specific artist/user.

        @param artist_id: SoundCloud user ID
        @type artist_id: str
        @param include_tracks: Include artist's tracks in response
        @type include_tracks: bool
        @param max_tracks: Maximum number of tracks to return
        @type max_tracks: int
        @return: Comprehensive artist information dictionary
        @rtype: Dict[str, Any]
        @raises: SoundCloudAPIError for API-related failures
        """
        if not artist_id or not artist_id.strip():
            raise SoundCloudAPIError("Artist ID cannot be empty")

        logger.info(
            "Fetching detailed artist information",
            extra={
                "artist_id": artist_id,
                "include_tracks": include_tracks,
                "max_tracks": max_tracks
            }
        )

        try:
            start_time = time.time()

            # Get basic user information
            user = self._make_request(f"/users/{artist_id}")
            
            # Process basic artist data
            artist_details = self._process_artist_data(user, include_external=True)

            # Add comprehensive metadata
            artist_details.update({
                "extraction_metadata": {
                    "timestamp": self._get_current_timestamp(),
                    "include_tracks": include_tracks,
                    "max_tracks": max_tracks
                }
            })

            # Get tracks if requested
            if include_tracks:
                try:
                    tracks_data = self._make_request(
                        f"/users/{artist_id}/tracks",
                        params={"limit": max_tracks}
                    )
                    
                    tracks = tracks_data if isinstance(tracks_data, list) else tracks_data.get("collection", [])
                    
                    # Process tracks
                    processed_tracks = []
                    for track in tracks[:max_tracks]:
                        processed_track = {
                            "id": track.get("id"),
                            "title": track.get("title"),
                            "duration": track.get("duration"),
                            "playback_count": track.get("playback_count", 0),
                            "favoritings_count": track.get("favoritings_count", 0),
                            "created_at": track.get("created_at"),
                            "external_urls": {
                                "soundcloud": track.get("permalink_url", "")
                            },
                            "uri": track.get("uri", "")
                        }
                        processed_tracks.append(processed_track)
                    
                    artist_details["tracks"] = {
                        "tracks": processed_tracks,
                        "count": len(processed_tracks),
                        "metadata": {
                            "extraction_timestamp": self._get_current_timestamp()
                        }
                    }
                except Exception as e:
                    logger.warning(f"Failed to fetch tracks for artist {artist_id}: {e}")
                    artist_details["tracks"] = {"error": str(e), "tracks": []}

            response_time = time.time() - start_time

            logger.info(
                "Artist details extraction completed",
                extra={
                    "artist_id": artist_id,
                    "artist_name": artist_details.get("name", "unknown"),
                    "response_time_ms": int(response_time * 1000)
                }
            )

            return artist_details

        except SoundCloudAPIError:
            raise
        except Exception as e:
            logger.exception(
                "Unexpected error during artist details extraction",
                extra={
                    "artist_id": artist_id,
                    "error_type": type(e).__name__
                }
            )
            raise SoundCloudAPIError(f"Unexpected error during artist details extraction: {e}") from e

    def _generate_embed_urls(self, permalink_url: str = "", user_id: Optional[str] = None) -> dict[str, str]:
        """
        Generate embeddable URLs for SoundCloud entities.

        @param permalink_url: SoundCloud permalink URL (e.g., https://soundcloud.com/username)
        @type permalink_url: str
        @param user_id: SoundCloud user ID (optional, used if permalink_url not provided)
        @type user_id: Optional[str]
        @return: Dictionary of embed URLs
        @rtype: Dict[str, str]
        """
        if not permalink_url and not user_id:
            return {}

        # If we only have user_id, we can't construct embed URL without permalink
        if not permalink_url:
            return {}

        # Clean URL - remove query parameters for embed URLs
        clean_url = permalink_url.split('?')[0] if '?' in permalink_url else permalink_url

        embed_urls = {
            "soundcloud_web": clean_url,
            "soundcloud_uri": f"soundcloud:user:{user_id}" if user_id else ""
        }

        # Generate embed URL using SoundCloud oEmbed format
        # Format: https://w.soundcloud.com/player/?url=<permalink_url>&...
        embed_urls["soundcloud_embed"] = f"https://w.soundcloud.com/player/?url={clean_url}&color=%23ff5500&auto_play=false&hide_related=false&show_comments=true&show_user=true&show_reposts=false&show_teaser=true&visual=true"
        
        # Compact embed (smaller player)
        embed_urls["soundcloud_embed_compact"] = f"https://w.soundcloud.com/player/?url={clean_url}&color=%23ff5500&auto_play=false&hide_related=false&show_comments=false&show_user=true&show_reposts=false&show_teaser=false&visual=true&height=81"

        return embed_urls

    def _process_artist_data(self, user: dict[str, Any], include_external: bool = False) -> dict[str, Any]:
        """
        Process and standardize user data from SoundCloud API response.

        Transforms SoundCloud user data to match Spotify artist structure for unified processing.

        @param user: Raw user data from SoundCloud API
        @param include_external: Whether to include external URLs and detailed metadata
        @return: Processed artist data compatible with Spotify format
        """
        # Map SoundCloud fields to Spotify-like structure
        permalink_url = user.get("permalink_url", "")
        user_id = str(user.get("id", ""))
        
        processed = {
            "id": user_id,
            "name": user.get("username", "") or user.get("full_name", ""),
            "popularity": min(100, max(0, user.get("followers_count", 0) // 100)),  # Rough popularity estimate
            "followers": {
                "total": user.get("followers_count", 0),
                "href": None
            },
            "genres": [],  # SoundCloud doesn't have genres per user
            "images": [],
            "uri": user.get("uri", ""),
            "href": permalink_url,
            "description": user.get("description", "")  # Artist bio/description
        }

        # Add avatar/avatar_url as image
        avatar_url = user.get("avatar_url", "")
        if avatar_url:
            processed["images"] = [{"url": avatar_url, "height": None, "width": None}]

        if include_external:
            external_urls = {
                "soundcloud": permalink_url
            }

            # Generate embed URLs
            embed_urls = self._generate_embed_urls(permalink_url, user_id)

            processed.update({
                "external_urls": external_urls,
                "embed_urls": embed_urls,
                "metadata": {
                    "total_followers": user.get("followers_count", 0),
                    "track_count": user.get("track_count", 0),
                    "playlist_count": user.get("playlist_count", 0),
                    "has_avatar": bool(avatar_url),
                    "has_description": bool(user.get("description")),
                    "soundcloud_url": permalink_url,
                    "soundcloud_uri": user.get("uri", ""),
                    "soundcloud_embed_url": embed_urls.get("soundcloud_embed", ""),
                    "extraction_timestamp": self._get_current_timestamp(),
                    "source": "soundcloud"
                }
            })

        return processed

    def _get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format."""
        return datetime.now().isoformat()


def main():
    """
    Command-line interface for SoundCloud extractor.

    Usage: python soundcloud_extractor.py [artist_name]
           python soundcloud_extractor.py --search [query]
           python soundcloud_extractor.py --artist-id [soundcloud_id]
    """
    import sys

    try:
        from apps.enrichment.utils.rich_utils import setup_rich_logging
        setup_rich_logging()
    except ImportError:
        logging.basicConfig(level=logging.INFO)

    try:
        extractor = SoundCloudExtractor()

        # Parse command line arguments
        if len(sys.argv) < 2:
            print("Usage: python soundcloud_extractor.py [artist_name]")
            print("       python soundcloud_extractor.py --search [query]")
            print("       python soundcloud_extractor.py --artist-id [soundcloud_id]")
            return

        if sys.argv[1] == "--search":
            if len(sys.argv) < 3:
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
                print(f"{i}. {artist['name']} (Followers: {artist['followers'].get('total', 0):,})")

        elif sys.argv[1] == "--artist-id":
            if len(sys.argv) < 3:
                print("Error: Artist ID required")
                return

            artist_id = sys.argv[2]
            print(f"\n📋 Getting detailed information for artist ID: {artist_id}")

            artist_details = extractor.get_artist_details(artist_id)
            print(f"\nArtist: {artist_details.get('name', 'Unknown')}")
            print(f"Followers: {artist_details.get('followers', {}).get('total', 0):,}")
            print(f"Tracks: {artist_details.get('metadata', {}).get('track_count', 0)}")
            print(f"URL: {artist_details.get('external_urls', {}).get('soundcloud', 'N/A')}")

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

            artist_details = extractor.get_artist_details(top_artist['id'])
            print(f"\nArtist: {artist_details.get('name', 'Unknown')}")
            print(f"Followers: {artist_details.get('followers', {}).get('total', 0):,}")
            print(f"Tracks: {artist_details.get('metadata', {}).get('track_count', 0)}")
            print(f"URL: {artist_details.get('external_urls', {}).get('soundcloud', 'N/A')}")

    except SoundCloudConfigurationError as e:
        print(f"Configuration Error: {e}")
        print("Please ensure SOUNDCLOUD_CLIENT_ID and SOUNDCLOUD_CLIENT_SECRET are set in your .env file")
        sys.exit(1)
    except SoundCloudAPIError as e:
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

