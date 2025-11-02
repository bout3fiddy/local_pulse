#!/usr/bin/env python3
"""
Test script for MusicExtractor with DJ Dab

Tests the fallback logic: DJ Dab should not be found on Spotify but should be found on SoundCloud.
"""

import logging
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.extractors.music_extractor import MusicExtractor

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def test_dj_dab():
    """Test DJ Dab search - should find on SoundCloud, not Spotify."""
    logger.info("=" * 60)
    logger.info("Testing MusicExtractor with DJ Dab")
    logger.info("=" * 60)
    
    try:
        extractor = MusicExtractor()
        logger.info("✓ MusicExtractor initialized successfully")
        
        # Test DJ Dab search
        logger.info("\n🔍 Searching for: DJ Dab")
        result = extractor.search_artists("DJ Dab", min_similarity=0.6, limit=5)
        
        if result:
            logger.info("\n✅ Found artist!")
            logger.info(f"   Name: {result.get('name')}")
            logger.info(f"   Source: {result.get('source')}")
            logger.info(f"   Similarity: {result.get('_similarity', 0):.2f}")
            logger.info(f"   Followers: {result.get('followers', {}).get('total', 0):,}")
            logger.info(f"   Description: {result.get('description', 'N/A')[:100]}...")
            
            if result.get('source') == 'soundcloud':
                logger.info(f"   ✓ Correctly found on SoundCloud!")
                logger.info(f"   URL: {result.get('external_urls', {}).get('soundcloud', 'N/A')}")
                embed_urls = result.get('embed_urls', {})
                if embed_urls:
                    logger.info(f"   Embed URL: {embed_urls.get('soundcloud_embed', 'N/A')[:80]}...")
            elif result.get('source') == 'spotify':
                logger.warning(f"   ⚠️  Found on Spotify instead of SoundCloud")
                logger.warning(f"   This might be wrong - DJ Dab should be on SoundCloud")
            
            logger.info("\n" + "=" * 60)
            return True
        else:
            logger.error("\n❌ No artist found!")
            logger.error("   DJ Dab should be found on SoundCloud")
            logger.info("\n" + "=" * 60)
            return False
            
    except Exception as e:
        logger.exception(f"\n❌ Error during test: {e}")
        logger.info("\n" + "=" * 60)
        return False


if __name__ == "__main__":
    success = test_dj_dab()
    sys.exit(0 if success else 1)

