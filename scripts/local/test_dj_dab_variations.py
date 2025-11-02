#!/usr/bin/env python3
"""
Test script for MusicExtractor with DJ Dab - testing fallback logic
"""

import logging
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.extractors.music_extractor import MusicExtractor

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


def test_dj_dab_variations():
    """Test DJ Dab with different search variations."""
    logger.info("=" * 60)
    logger.info("Testing MusicExtractor with DJ Dab variations")
    logger.info("=" * 60)
    
    extractor = MusicExtractor()
    
    # Test 1: "DJ Dab" - should find on Spotify (but wrong one)
    logger.info("\n🔍 Test 1: Searching for 'DJ Dab'")
    result1 = extractor.search_artists("DJ Dab", min_similarity=0.6)
    if result1:
        logger.info(f"   Found: {result1.get('name')} on {result1.get('source')}")
        logger.info(f"   URL: {result1.get('external_urls', {}).get('soundcloud') or result1.get('url', 'N/A')}")
    
    # Test 2: "DJ DAB Officiel" - should find on SoundCloud
    logger.info("\n🔍 Test 2: Searching for 'DJ DAB Officiel'")
    result2 = extractor.search_artists("DJ DAB Officiel", min_similarity=0.6)
    if result2:
        logger.info(f"   Found: {result2.get('name')} on {result2.get('source')}")
        logger.info(f"   URL: {result2.get('external_urls', {}).get('soundcloud') or result2.get('url', 'N/A')}")
        if 'boss-jafa' in str(result2.get('external_urls', {}).get('soundcloud', '')):
            logger.info(f"   ✓ Correct DJ Dab found!")
    
    # Test 3: "boss-jafa" - should find on SoundCloud
    logger.info("\n🔍 Test 3: Searching for 'boss-jafa'")
    result3 = extractor.search_artists("boss-jafa", min_similarity=0.6)
    if result3:
        logger.info(f"   Found: {result3.get('name')} on {result3.get('source')}")
        logger.info(f"   URL: {result3.get('external_urls', {}).get('soundcloud') or result3.get('url', 'N/A')}")
    
    logger.info("\n" + "=" * 60)
    logger.info("Summary:")
    logger.info(f"  'DJ Dab' → {result1.get('source') if result1 else 'None'}")
    logger.info(f"  'DJ DAB Officiel' → {result2.get('source') if result2 else 'None'}")
    logger.info(f"  'boss-jafa' → {result3.get('source') if result3 else 'None'}")


if __name__ == "__main__":
    test_dj_dab_variations()

