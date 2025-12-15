#!/usr/bin/env python3
"""
Test script for EnrichmentWithVision with new batch consolidation.

Usage:
    python scripts/cli/test_enrichment_with_vision.py --poster-id <uuid>
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.ingestion.core.database import get_database_pool
from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def test_enrichment(poster_id: str):
    """Test EnrichmentWithVision enrichment."""
    logger.info("=" * 60)
    logger.info(f"TESTING ENRICHMENT WITH VISION FOR POSTER: {poster_id}")
    logger.info("=" * 60)
    
    db_pool = await get_database_pool()
    try:
        enricher = EnrichmentWithVision(db_pool)
        
        logger.info("🔄 Running enrichment...")
        success, enrichment_data, error = await enricher.enrich_poster(poster_id)
        
        if not success:
            logger.error(f"❌ Enrichment failed: {error}")
            return 1
        
        logger.info("✅ Enrichment complete!")
        logger.info(f"   Entities: {len(enrichment_data.get('entities', []))}")
        logger.info(f"   Events: {len(enrichment_data.get('events', []))}")
        logger.info(f"   Event page URL: {enrichment_data.get('event_page_url', 'None')}")
        
        # Store results
        logger.info("💾 Storing results...")
        stored = await enricher.store_enrichment_results(poster_id, enrichment_data)
        
        if stored:
            logger.info("✅ Results stored successfully!")
        else:
            logger.error("❌ Failed to store results")
            return 1
        
        return 0
        
    finally:
        await db_pool.close()


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Test EnrichmentWithVision")
    parser.add_argument('--poster-id', required=True, help='Poster UUID')
    args = parser.parse_args()
    
    exit_code = asyncio.run(test_enrichment(args.poster_id))
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
