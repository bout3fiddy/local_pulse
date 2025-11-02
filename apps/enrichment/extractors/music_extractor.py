"""
Music Extractor - Unified Interface for Spotify and SoundCloud

Purpose:
    Provides a unified interface for searching artists across multiple music platforms.
    Tries Spotify first, then falls back to SoundCloud for obscure artists not available
    on Spotify. Uses similarity matching to ensure accurate results.

Critical Components:
    - MusicExtractor: Main class wrapping Spotify and SoundCloud extractors
    - search_artists(): Unified search with automatic fallback logic
    - _find_best_match(): Name matching using difflib SequenceMatcher
    - Fallback logic when Spotify match quality is poor

Navigation Guide:
    1. Initialize MusicExtractor()
    2. Use search_artists(entity_name, min_similarity=0.6) for artist search
    3. Returns standardized format with 'source' field indicating provider
    4. Automatic fallback to SoundCloud if Spotify doesn't find good match

Design Decisions:
    - Try Spotify first (more comprehensive data)
    - Fallback to SoundCloud only if Spotify match quality is poor (< 0.6 similarity)
    - Use same similarity threshold as existing enrichment_with_vision.py logic
    - Standardized response format compatible with existing code
    - Comprehensive logging for debugging fallback decisions

Dependencies:
    - Used by: EnrichmentWithVision for musical entity enrichment
    - Depends on: spotify_extractor, soundcloud_extractor, difflib
    - External: Spotify API, SoundCloud API

Example Usage:
    from apps.enrichment.extractors.music_extractor import MusicExtractor

    extractor = MusicExtractor()
    result = extractor.search_artists("DJ Dab", min_similarity=0.6)
    if result:
        print(f"Found: {result['name']} from {result['source']}")
"""

import difflib
import logging
from typing import Any, Optional

from apps.enrichment.extractors.soundcloud_extractor import (
    SoundCloudAPIError,
    SoundCloudConfigurationError,
    SoundCloudExtractor,
)
from apps.enrichment.extractors.spotify_extractor import (
    SpotifyAPIError,
    SpotifyConfigurationError,
    SpotifyExtractor,
)

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_MIN_SIMILARITY = 0.6  # Same threshold as enrichment_with_vision.py


class MusicExtractorError(Exception):
    """Base exception for Music extractor errors."""
    pass


class MusicExtractor:
    """
    Unified music extractor that tries Spotify first, then SoundCloud as fallback.

    Provides a single interface for searching artists across multiple platforms
    with automatic fallback logic for obscure artists.
    """

    def __init__(
        self,
        spotify_client_id: Optional[str] = None,
        spotify_client_secret: Optional[str] = None,
        soundcloud_client_id: Optional[str] = None,
        soundcloud_client_secret: Optional[str] = None
    ):
        """
        Initialize music extractor with Spotify and SoundCloud clients.

        @param spotify_client_id: Spotify Client ID (optional, uses env var)
        @type spotify_client_id: Optional[str]
        @param spotify_client_secret: Spotify Client Secret (optional, uses env var)
        @type spotify_client_secret: Optional[str]
        @param soundcloud_client_id: SoundCloud Client ID (optional, uses env var)
        @type soundcloud_client_id: Optional[str]
        @param soundcloud_client_secret: SoundCloud Client Secret (optional, uses env var)
        @type soundcloud_client_secret: Optional[str]
        """
        # Initialize Spotify extractor (may fail if not configured)
        self.spotify_extractor: Optional[SpotifyExtractor] = None
        try:
            self.spotify_extractor = SpotifyExtractor(
                client_id=spotify_client_id,
                client_secret=spotify_client_secret
            )
            logger.debug("Spotify extractor initialized successfully")
        except (SpotifyConfigurationError, Exception) as e:
            logger.warning(f"Spotify extractor not available: {e}")

        # Initialize SoundCloud extractor (may fail if not configured)
        self.soundcloud_extractor: Optional[SoundCloudExtractor] = None
        try:
            self.soundcloud_extractor = SoundCloudExtractor(
                client_id=soundcloud_client_id,
                client_secret=soundcloud_client_secret
            )
            logger.debug("SoundCloud extractor initialized successfully")
        except (SoundCloudConfigurationError, Exception) as e:
            logger.warning(f"SoundCloud extractor not available: {e}")

        if not self.spotify_extractor and not self.soundcloud_extractor:
            raise MusicExtractorError(
                "At least one music extractor (Spotify or SoundCloud) must be configured"
            )

    def search_artists(
        self,
        entity_name: str,
        min_similarity: float = DEFAULT_MIN_SIMILARITY,
        limit: int = 5
    ) -> Optional[dict[str, Any]]:
        """
        Search for artist across Spotify and SoundCloud with automatic fallback.

        Tries Spotify first. If match quality is poor (< min_similarity) or no results,
        falls back to SoundCloud.

        @param entity_name: Artist name to search for
        @type entity_name: str
        @param min_similarity: Minimum similarity score for acceptable match (0.0-1.0)
        @type min_similarity: float
        @param limit: Maximum number of results to consider from each provider
        @type limit: int
        @return: Artist data dictionary with 'source' field, or None if not found
        @rtype: Optional[Dict[str, Any]]
        """
        if not entity_name or not entity_name.strip():
            logger.warning("Empty entity name provided to search_artists")
            return None

        entity_name_lower = entity_name.lower().strip()
        logger.info(f"Searching for artist: {entity_name}")

        # Try Spotify first
        if self.spotify_extractor:
            try:
                spotify_result = self._try_spotify(entity_name, entity_name_lower, min_similarity, limit)
                if spotify_result:
                    logger.info(f"✓ Found on Spotify: {spotify_result.get('name')} (similarity: {spotify_result.get('_similarity', 0):.2f})")
                    return spotify_result
                else:
                    logger.info(f"✗ No good Spotify match found (similarity < {min_similarity})")
            except Exception as e:
                logger.warning(f"Spotify search failed: {e}, trying SoundCloud fallback")

        # Fallback to SoundCloud
        if self.soundcloud_extractor:
            try:
                soundcloud_result = self._try_soundcloud(entity_name, entity_name_lower, min_similarity, limit)
                if soundcloud_result:
                    logger.info(f"✓ Found on SoundCloud: {soundcloud_result.get('name')} (similarity: {soundcloud_result.get('_similarity', 0):.2f})")
                    return soundcloud_result
                else:
                    logger.info(f"✗ No good SoundCloud match found")
            except Exception as e:
                logger.warning(f"SoundCloud search failed: {e}")

        logger.warning(f"No artist found for: {entity_name}")
        return None

    def _try_spotify(
        self,
        entity_name: str,
        entity_name_lower: str,
        min_similarity: float,
        limit: int
    ) -> Optional[dict[str, Any]]:
        """
        Try to find artist on Spotify with similarity matching.

        @param entity_name: Original entity name
        @param entity_name_lower: Lowercased entity name
        @param min_similarity: Minimum similarity threshold
        @param limit: Maximum results to consider
        @return: Best matching artist or None
        """
        if not self.spotify_extractor:
            return None

        artists = self.spotify_extractor.search_artists(entity_name, limit=limit, include_external=True)
        if not artists:
            return None

        # Find best matching artist using same logic as enrichment_with_vision.py
        best_artist = None
        best_score = 0.0

        for artist in artists:
            artist_name = artist.get('name', '').lower().strip()

            # Exact match (case-insensitive)
            if artist_name == entity_name_lower:
                best_artist = artist
                best_score = 1.0
                logger.debug(f"   🎯 Exact match found: {artist.get('name')}")
                break

            # Calculate similarity ratio
            similarity = difflib.SequenceMatcher(None, entity_name_lower, artist_name).ratio()

            # Also check if entity name is contained in artist name
            if entity_name_lower in artist_name:
                similarity = max(similarity, 0.8)  # Boost for substring match

            if similarity > best_score:
                best_score = similarity
                best_artist = artist

        # Only return if similarity meets threshold
        if best_artist and best_score >= min_similarity:
            result = best_artist.copy()
            result['source'] = 'spotify'
            result['_similarity'] = best_score
            return result

        return None

    def _try_soundcloud(
        self,
        entity_name: str,
        entity_name_lower: str,
        min_similarity: float,
        limit: int
    ) -> Optional[dict[str, Any]]:
        """
        Try to find artist on SoundCloud with similarity matching.

        @param entity_name: Original entity name
        @param entity_name_lower: Lowercased entity name
        @param min_similarity: Minimum similarity threshold
        @param limit: Maximum results to consider
        @return: Best matching artist or None
        """
        if not self.soundcloud_extractor:
            return None

        artists = self.soundcloud_extractor.search_artists(entity_name, limit=limit, include_external=True)
        if not artists:
            return None

        # Find best matching artist using same logic as Spotify
        best_artist = None
        best_score = 0.0

        for artist in artists:
            artist_name = artist.get('name', '').lower().strip()

            # Exact match (case-insensitive)
            if artist_name == entity_name_lower:
                best_artist = artist
                best_score = 1.0
                logger.debug(f"   🎯 Exact match found: {artist.get('name')}")
                break

            # Calculate similarity ratio
            similarity = difflib.SequenceMatcher(None, entity_name_lower, artist_name).ratio()

            # Also check if entity name is contained in artist name
            if entity_name_lower in artist_name:
                similarity = max(similarity, 0.8)  # Boost for substring match

            if similarity > best_score:
                best_score = similarity
                best_artist = artist

        # Only return if similarity meets threshold
        if best_artist and best_score >= min_similarity:
            result = best_artist.copy()
            result['source'] = 'soundcloud'
            result['_similarity'] = best_score
            return result

        return None


def main():
    """
    Command-line interface for music extractor.

    Usage: python music_extractor.py [artist_name]
    """
    import sys

    try:
        from apps.enrichment.utils.rich_utils import setup_rich_logging
        setup_rich_logging()
    except ImportError:
        logging.basicConfig(level=logging.INFO)

    try:
        extractor = MusicExtractor()

        if len(sys.argv) < 2:
            print("Usage: python music_extractor.py [artist_name]")
            return

        artist_name = " ".join(sys.argv[1:])
        print(f"\n🎵 Searching for artist: {artist_name}")

        result = extractor.search_artists(artist_name)

        if result:
            print(f"\n✓ Found artist:")
            print(f"  Name: {result.get('name', 'Unknown')}")
            print(f"  Source: {result.get('source', 'unknown')}")
            print(f"  Similarity: {result.get('_similarity', 0):.2f}")
            print(f"  Followers: {result.get('followers', {}).get('total', 0):,}")
            if result.get('external_urls'):
                url = result['external_urls'].get('spotify') or result['external_urls'].get('soundcloud', '')
                if url:
                    print(f"  URL: {url}")
        else:
            print("\n✗ Artist not found on Spotify or SoundCloud")

    except MusicExtractorError as e:
        print(f"Configuration Error: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nSearch cancelled by user")
        sys.exit(0)
    except Exception as e:
        print(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

