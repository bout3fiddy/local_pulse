#!/usr/bin/env python3
"""
Run Stage 2: Entity Enrichment locally.

Purpose:
    Runs the complete Stage 2 pipeline:
    - Loads vision analysis data from Stage 1
    - Enriches entities with external APIs (Spotify, Google Places, Google KG)
    - Parses website content for event details (dates, times, pricing)
    - Consolidates and filters enrichment results
    - Stores enriched data to database

Usage:
    poetry run python scripts/local/run_stage2.py <poster_id>
"""

import asyncio
import asyncpg
import logging
import os
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_stage2(poster_id: str):
    """
    Run Stage 2 pipeline: Entity Enrichment.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @return: Success status
    @rtype: bool
    """
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.info("=" * 80)
    logger.info("STAGE 2: ENTITY ENRICHMENT")
    logger.info("=" * 80)
    logger.info("")
    logger.info(f"📋 Poster ID: {poster_id}")
    logger.info(f"📊 Database: {database_url.split('@')[1]}")
    logger.info("")
    
    # Initialize database connection
    db_pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        command_timeout=60
    )
    
    try:
        # Verify poster exists and has vision analysis
        async with db_pool.acquire() as conn:
            poster = await conn.fetchrow(
                "SELECT poster_id, status FROM posters WHERE poster_id = $1",
                poster_id
            )
            
            if not poster:
                logger.error(f"❌ Poster {poster_id} not found in database")
                return False
            
            vision = await conn.fetchrow(
                "SELECT poster_id FROM vision_analysis WHERE poster_id = $1",
                poster_id
            )
            
            if not vision:
                logger.error(f"❌ Vision analysis not found for poster {poster_id}")
                logger.error("   Run Stage 1 first!")
                return False
            
            logger.info(f"✅ Found poster with status: {poster['status']}")
            logger.info(f"✅ Found vision analysis data")
        
        logger.info("")
        
        # Run Stage 2 enrichment
        from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
        
        enricher = EnrichmentWithVision(db_pool)
        
        logger.info("🚀 Running enrichment pipeline...")
        start_time = time.time()
        
        success, enrichment_data, error = await enricher.enrich_poster(poster_id)
        
        if not success:
            logger.error(f"❌ Enrichment failed: {error}")
            return False
        
        # Store results
        logger.info("💾 Storing enrichment results...")
        await enricher.store_enrichment_results(poster_id, enrichment_data)
        
        processing_time = time.time() - start_time
        
        logger.info("")
        logger.info(f"✅ Stage 2 complete ({processing_time:.2f}s)")
        logger.info(f"   Entities enriched: {len(enrichment_data.get('entities', []))}")
        logger.info(f"   Events: {len(enrichment_data.get('events', []))}")
        logger.info(f"   Total API calls: {enrichment_data.get('total_api_calls', 0)}")
        logger.info("")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Stage 2 failed: {e}", exc_info=True)
        return False
        
    finally:
        await db_pool.close()


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/local/run_stage2.py <poster_id>")
        return 1
    
    poster_id = sys.argv[1]
    
    success = await run_stage2(poster_id)
    
    if success:
        logger.info("=" * 80)
        logger.info("✅ STAGE 2 COMPLETE!")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"View results:")
        logger.info(f"   http://localhost:8000/event/{poster_id}")
        logger.info("")
        return 0
    else:
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

