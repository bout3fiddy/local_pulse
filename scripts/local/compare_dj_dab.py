#!/usr/bin/env python3
"""
Test script to compare Spotify vs SoundCloud results for DJ Dab
"""

import logging
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.extractors.spotify_extractor import SpotifyExtractor
from apps.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


def test_comparison():
    """Compare Spotify and SoundCloud results for DJ Dab."""
    logger.info("=" * 60)
    logger.info("Comparing Spotify vs SoundCloud for 'DJ Dab'")
    logger.info("=" * 60)
    
    # Test Spotify
    logger.info("\n📱 Testing Spotify...")
    try:
        spotify = SpotifyExtractor()
        spotify_results = spotify.search_artists("DJ Dab", limit=5, include_external=True)
        logger.info(f"   Found {len(spotify_results)} results")
        for i, artist in enumerate(spotify_results[:3], 1):
            logger.info(f"   {i}. {artist.get('name')} (ID: {artist.get('id')}, Followers: {artist.get('followers', {}).get('total', 0)})")
            logger.info(f"      URL: {artist.get('external_urls', {}).get('spotify', 'N/A')}")
    except Exception as e:
        logger.error(f"   Spotify error: {e}")
    
    # Test SoundCloud
    logger.info("\n🎵 Testing SoundCloud...")
    try:
        soundcloud = SoundCloudExtractor()
        sc_results = soundcloud.search_artists("DJ Dab", limit=5, include_external=True)
        logger.info(f"   Found {len(sc_results)} results")
        for i, artist in enumerate(sc_results[:3], 1):
            logger.info(f"   {i}. {artist.get('name')} (ID: {artist.get('id')}, Followers: {artist.get('followers', {}).get('total', 0)})")
            logger.info(f"      URL: {artist.get('external_urls', {}).get('soundcloud', 'N/A')}")
            logger.info(f"      Description: {artist.get('description', 'N/A')[:60]}...")
            
            # Check if this is the correct one
            if 'boss-jafa' in artist.get('external_urls', {}).get('soundcloud', ''):
                logger.info(f"      ✓ This is the correct DJ Dab!")
    except Exception as e:
        logger.error(f"   SoundCloud error: {e}")
        import traceback
        traceback.print_exc()
    
    logger.info("\n" + "=" * 60)


if __name__ == "__main__":
    test_comparison()

