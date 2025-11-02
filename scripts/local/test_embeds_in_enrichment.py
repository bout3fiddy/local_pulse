#!/usr/bin/env python3
"""Test that SoundCloud embed URLs flow through to enrichment results"""

import asyncio
import logging
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


async def test_soundcloud_embeds_in_enrichment():
    """Test that SoundCloud embed URLs are included in enrichment results."""
    logger.info("=" * 60)
    logger.info("Testing SoundCloud embeds in enrichment pipeline")
    logger.info("=" * 60)
    
    entity = {
        'name': 'DJ DAB Officiel',
        'entity_type': 'Musical Performer',
        'confidence': 0.85,
        'search_query': 'DJ DAB Officiel'
    }
    
    db_pool = None
    enricher = EnrichmentWithVision(db_pool)
    
    logger.info("\n🔍 Running enrichment for 'DJ DAB Officiel' (should find on SoundCloud)...")
    try:
        results = await enricher._run_enrichment_providers(
            entity=entity,
            search_query="DJ DAB Officiel",
            vision_context={}
        )
        
        if 'spotify' in results:
            spotify_data = results['spotify']
            logger.info(f"\n✅ Music Data Retrieved:")
            logger.info(f"   Name: {spotify_data.get('name')}")
            logger.info(f"   Source: {spotify_data.get('source', 'spotify (legacy)')}")
            logger.info(f"   URL: {spotify_data.get('url', 'N/A')}")
            
            embed_urls = spotify_data.get('embed_urls', {})
            if embed_urls:
                logger.info(f"\n   📺 Embed URLs:")
                for key, value in embed_urls.items():
                    if 'soundcloud' in key.lower():
                        logger.info(f"   ✓ {key}: {value[:80]}...")
                    elif 'spotify' in key.lower():
                        logger.info(f"   - {key}: {value[:80]}...")
                
                if 'soundcloud_embed' in embed_urls:
                    logger.info(f"\n   ✅ SoundCloud embed URL is included!")
                else:
                    logger.warning(f"\n   ⚠️  No SoundCloud embed URL found")
            else:
                logger.warning(f"\n   ⚠️  No embed URLs found at all")
        else:
            logger.error("No music data found")
            
    except Exception as e:
        logger.exception(f"Error: {e}")
    
    logger.info("\n" + "=" * 60)


if __name__ == "__main__":
    asyncio.run(test_soundcloud_embeds_in_enrichment())

