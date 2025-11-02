#!/usr/bin/env python3
"""
Test full enrichment flow with DJ Dab entity
"""

import asyncio
import logging
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
from apps.shared.entity_types import EntityType

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


async def test_dj_dab_enrichment():
    """Test full enrichment flow with DJ Dab entity."""
    logger.info("=" * 60)
    logger.info("Testing full enrichment flow with DJ Dab")
    logger.info("=" * 60)
    
    # Create a mock entity like what would come from vision extraction
    entity = {
        'name': 'DJ Dab',
        'entity_type': 'Musical Performer',
        'confidence': 0.85,
        'search_query': 'DJ Dab'
    }
    
    # Mock db_pool (we won't actually use it for this test)
    db_pool = None
    
    # Create enricher
    enricher = EnrichmentWithVision(db_pool)
    
    # Test the _run_enrichment_providers method
    logger.info("\n🔍 Running enrichment for DJ Dab...")
    try:
        results = await enricher._run_enrichment_providers(
            entity=entity,
            search_query="DJ Dab",
            vision_context={}
        )
        
        logger.info("\n✅ Enrichment completed!")
        logger.info(f"Results keys: {list(results.keys())}")
        
        if 'spotify' in results:
            spotify_data = results['spotify']
            logger.info(f"\n🎵 Music Data:")
            logger.info(f"   Name: {spotify_data.get('name')}")
            logger.info(f"   Source: {spotify_data.get('source', 'spotify (legacy)')}")
            logger.info(f"   URL: {spotify_data.get('url', 'N/A')}")
            logger.info(f"   Followers: {spotify_data.get('followers', 0):,}")
            logger.info(f"   Description: {spotify_data.get('description', 'N/A')[:100]}...")
            
            embed_urls = spotify_data.get('embed_urls', {})
            if embed_urls:
                logger.info(f"   Embed URLs: {list(embed_urls.keys())}")
                if 'soundcloud_embed' in embed_urls:
                    logger.info(f"   SoundCloud Embed: {embed_urls['soundcloud_embed'][:80]}...")
                elif 'spotify_embed' in embed_urls:
                    logger.info(f"   Spotify Embed: {embed_urls['spotify_embed'][:80]}...")
            
            if spotify_data.get('source') == 'soundcloud':
                logger.info(f"\n   ✓ Successfully found on SoundCloud!")
            else:
                logger.warning(f"\n   ⚠️  Found on Spotify - may not be the correct DJ Dab")
        else:
            logger.warning("No music data found in results")
            
    except Exception as e:
        logger.exception(f"Error during enrichment: {e}")
    
    logger.info("\n" + "=" * 60)


if __name__ == "__main__":
    asyncio.run(test_dj_dab_enrichment())

