#!/usr/bin/env python3
"""
Rerun enrichment for a specific poster.

This script:
1. Clears entities, events, and vision_analysis for the poster
2. Runs Stage 2 (pre-enrichment) - scrapes websites, runs vision analysis
3. Runs Stage 3 (deep enrichment) - enriches entities and extracts event details

Usage:
    python scripts/rerun_enrichment.py <poster_id>
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.ingestion.core.database import get_database_pool
from apps.enrichment.config import load_config
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def clear_enrichment_data(poster_id: str, db_pool):
    """
    Clear entities, events, and vision_analysis for the poster.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    """
    async with db_pool.acquire() as conn:
        # Count what will be deleted
        entities_count = await conn.fetchval(
            "SELECT COUNT(*) FROM entities WHERE poster_id = $1",
            poster_id
        )
        events_count = await conn.fetchval(
            "SELECT COUNT(*) FROM events WHERE poster_id = $1",
            poster_id
        )
        vision_count = await conn.fetchval(
            "SELECT COUNT(*) FROM vision_analysis WHERE poster_id = $1",
            poster_id
        )
        
        logger.info(f"📊 Current counts for poster {poster_id}:")
        logger.info(f"   Entities: {entities_count}")
        logger.info(f"   Events: {events_count}")
        logger.info(f"   Vision analysis records: {vision_count}")
        
        # Delete in correct order (respecting foreign keys)
        logger.info("🗑️  Deleting entities...")
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        
        logger.info("🗑️  Deleting events...")
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        
        logger.info("🗑️  Deleting vision_analysis...")
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        
        logger.info("✅ Cleared all enrichment data")


async def rerun_enrichment(poster_id: str):
    """
    Rerun full enrichment pipeline for a poster.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    """
    logger.info("=" * 60)
    logger.info(f"RERUNNING ENRICHMENT FOR POSTER: {poster_id}")
    logger.info("=" * 60)
    
    try:
        # Initialize database pool
        logger.info("🔌 Connecting to database...")
        db_pool = await get_database_pool()
        logger.info("✅ Database connected")
        
        # Step 1: Clear existing enrichment data
        logger.info("")
        logger.info("=" * 60)
        logger.info("STEP 1: CLEARING EXISTING DATA")
        logger.info("=" * 60)
        await clear_enrichment_data(poster_id, db_pool)
        
        # Step 2: Run Stage 2 (Pre-Enrichment)
        logger.info("")
        logger.info("=" * 60)
        logger.info("STEP 2: PRE-ENRICHMENT (Stage 2)")
        logger.info("=" * 60)
        logger.info("  - Website scraping (Context Doc)")
        logger.info("  - Vision analysis (with Context Doc)")
        logger.info("  - Venue resolution (Google Places)")
        logger.info("")
        
        enrichment_config = load_config()
        pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
        
        pre_result = await pre_enricher.process(poster_id)
        
        if not pre_result.success:
            logger.error(f"❌ Stage 2 failed: {pre_result.error}")
            return 1
        
        logger.info(f"✅ Stage 2 complete: {pre_result.processing_time:.2f}s")
        logger.info(f"   Entities found: {len(pre_result.vision_result.get('entities', []))}")
        logger.info(f"   Events found: {len(pre_result.vision_result.get('events', []))}")
        if pre_result.venue_data:
            logger.info(f"   Venue resolved: {pre_result.venue_data.get('name', 'Unknown')}")
        
        # Step 3: Run Stage 3 (Deep Enrichment)
        logger.info("")
        logger.info("=" * 60)
        logger.info("STEP 3: DEEP ENRICHMENT (Stage 3)")
        logger.info("=" * 60)
        logger.info("  - Entity enrichment and screening")
        logger.info("  - Event data extraction")
        logger.info("  - Context document building")
        logger.info("")
        
        enricher = EnrichmentWithVision(db_pool)
        success, enrichment_data, error = await enricher.enrich_poster(poster_id)
        
        if not success:
            logger.error(f"❌ Stage 3 failed: {error}")
            return 1
        
        if enrichment_data:
            await enricher.store_enrichment_results(poster_id, enrichment_data)
            logger.info("✅ Stage 3 complete")
            logger.info(f"   Events stored: {len(enrichment_data.get('events', []))}")
            logger.info(f"   Entities stored: {len(enrichment_data.get('entities', []))}")
        else:
            logger.warning("⚠️  Stage 3 completed but no enrichment data returned")
        
        logger.info("")
        logger.info("=" * 60)
        logger.info("ENRICHMENT COMPLETE")
        logger.info("=" * 60)
        logger.info(f"✅ Poster {poster_id} has been re-enriched")
        
        return 0
        
    except Exception as e:
        logger.error(f"❌ Enrichment failed: {e}", exc_info=True)
        return 1
    
    finally:
        # Close database pool
        if 'db_pool' in locals():
            await db_pool.close()
            logger.info("🔌 Database connection closed")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Rerun enrichment for a specific poster",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Rerun enrichment for a poster
  python scripts/rerun_enrichment.py 2aa51a07-837b-48d3-b778-67904d958ed7
        """
    )
    
    parser.add_argument(
        'poster_id',
        type=str,
        help='Poster UUID to rerun enrichment for'
    )
    
    args = parser.parse_args()
    
    # Run async pipeline
    exit_code = asyncio.run(rerun_enrichment(args.poster_id))
    
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
