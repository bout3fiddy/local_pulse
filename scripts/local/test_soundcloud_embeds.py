#!/usr/bin/env python3
"""Test SoundCloud embed URLs"""

import logging
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.extractors.music_extractor import MusicExtractor

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


def test_soundcloud_embeds():
    """Test that SoundCloud embed URLs are included."""
    logger.info("=" * 60)
    logger.info("Testing SoundCloud embed URLs")
    logger.info("=" * 60)
    
    extractor = MusicExtractor()
    
    # Search for DJ DAB Officiel - should find on SoundCloud
    logger.info("\n🔍 Searching for 'DJ DAB Officiel' (should find on SoundCloud)...")
    result = extractor.search_artists("DJ DAB Officiel", min_similarity=0.6, limit=5)
    
    if result:
        logger.info(f"\n✅ Found: {result.get('name')}")
        logger.info(f"   Source: {result.get('source')}")
        
        embed_urls = result.get('embed_urls', {})
        logger.info(f"\n   Embed URLs:")
        logger.info(f"   Keys: {list(embed_urls.keys())}")
        
        if 'soundcloud_embed' in embed_urls:
            logger.info(f"   ✓ SoundCloud embed URL found!")
            logger.info(f"   Full embed: {embed_urls['soundcloud_embed'][:100]}...")
            logger.info(f"   Compact embed: {embed_urls.get('soundcloud_embed_compact', 'N/A')[:100]}...")
            logger.info(f"   Web URL: {embed_urls.get('soundcloud_web', 'N/A')}")
        else:
            logger.warning(f"   ⚠️  No SoundCloud embed URLs found!")
            logger.warning(f"   Available keys: {list(embed_urls.keys())}")
    else:
        logger.error("No result found")
    
    logger.info("\n" + "=" * 60)


if __name__ == "__main__":
    test_soundcloud_embeds()

