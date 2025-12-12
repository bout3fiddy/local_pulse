#!/usr/bin/env python3
"""
Rerun enrichment for ALL posters in the database.

This script:
1) Gets all poster IDs from the database
2) Clears enrichment data for each poster
3) Runs Stage 2 (pre-enrichment) and Stage 3 (deep enrichment)
4) Shows progress and summary statistics

Usage:
    python scripts/rerun_all_enrichment.py
    python scripts/rerun_all_enrichment.py --limit 10  # Only process first 10 posters
    python scripts/rerun_all_enrichment.py --status enriched  # Only re-enrich already enriched posters
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import List, Optional

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.ingestion.core.database import get_database_pool
from apps.enrichment.config import load_config
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def clear_enrichment_data(poster_id: str, db_pool):
    """
    Clear entities, events, vision_analysis, and cost metrics for the poster.
    
    Note: Due to UNIQUE(name, entity_type) constraint, we need to delete entities
    for this poster first, then ensure any global duplicates are also handled.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    """
    async with db_pool.acquire() as conn:
        # Delete in correct order (respecting foreign keys)
        await conn.execute("DELETE FROM api_call_metrics WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM poster_costs WHERE poster_id = $1", poster_id)
        
        # Delete entities for this poster
        # Note: Due to UNIQUE(name, entity_type) constraint, we need to be careful
        # Delete by poster_id first
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        
        # Reset poster status to rerun
        await conn.execute(
            "UPDATE posters SET status = 'pending_pre_enrichment', enriched_at = NULL WHERE poster_id = $1",
            poster_id
        )


async def get_all_poster_ids(
    db_pool,
    status_filter: Optional[str] = None,
    limit: Optional[int] = None
) -> List[str]:
    """
    Get all poster IDs from database.
    
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param status_filter: Optional status filter (e.g., 'enriched', 'pending_pre_enrichment')
    @type status_filter: Optional[str]
    @param limit: Optional limit on number of posters
    @type limit: Optional[int]
    @return: List of poster UUIDs
    @rtype: List[str]
    """
    async with db_pool.acquire() as conn:
        query = "SELECT poster_id FROM posters"
        params = []
        
        if status_filter:
            query += " WHERE status = $1"
            params.append(status_filter)
        
        query += " ORDER BY created_at DESC"
        
        if limit:
            query += f" LIMIT ${len(params) + 1}"
            params.append(limit)
        
        rows = await conn.fetch(query, *params)
        return [str(row['poster_id']) for row in rows]


async def rerun_enrichment_for_poster(
    poster_id: str,
    db_pool,
    enrichment_config
) -> tuple[bool, Optional[str]]:
    """
    Rerun enrichment for a single poster.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param enrichment_config: Enrichment configuration
    @type enrichment_config: WorkerConfig
    @return: Tuple of (success, error_message)
    @rtype: tuple[bool, Optional[str]]
    """
    try:
        # Clear existing enrichment data
        await clear_enrichment_data(poster_id, db_pool)
        
        # Run Stage 2 (Pre-Enrichment)
        pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
        pre_result = await pre_enricher.process(poster_id)
        
        if not pre_result.success:
            return False, f"Stage 2 failed: {pre_result.error}"
        
        # Run Stage 3 (Deep Enrichment)
        deep_enricher = DeepEnrichmentProcessor(db_pool, enrichment_config)
        deep_result = await deep_enricher.process(poster_id)
        
        if not deep_result.success:
            return False, f"Stage 3 failed: {deep_result.error}"
        
        return True, None
        
    except Exception as e:
        logger.error(f"Error processing poster {poster_id}: {e}", exc_info=True)
        return False, str(e)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Rerun enrichment for all posters in the database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/rerun_all_enrichment.py
  python scripts/rerun_all_enrichment.py --limit 10
  python scripts/rerun_all_enrichment.py --status enriched
  python scripts/rerun_all_enrichment.py --status enriched --limit 5
        """
    )
    
    parser.add_argument(
        '--status',
        type=str,
        help='Filter by poster status (e.g., "enriched", "pending_pre_enrichment")'
    )
    
    parser.add_argument(
        '--limit',
        type=int,
        help='Limit number of posters to process'
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Show what would be processed without actually running enrichment'
    )
    
    args = parser.parse_args()
    
    async def runner():
        db_pool = await get_database_pool()
        try:
            # Get all poster IDs
            logger.info("📋 Fetching poster IDs from database...")
            poster_ids = await get_all_poster_ids(
                db_pool,
                status_filter=args.status,
                limit=args.limit
            )
            
            if not poster_ids:
                logger.warning("⚠️  No posters found matching criteria")
                return 0
            
            logger.info(f"✅ Found {len(poster_ids)} poster(s) to process")
            
            if args.dry_run:
                logger.info("🔍 DRY RUN MODE - Would process these posters:")
                for i, poster_id in enumerate(poster_ids, 1):
                    logger.info(f"  {i}. {poster_id}")
                return 0
            
            # Load enrichment config once
            enrichment_config = load_config()
            
            # Process each poster
            logger.info("")
            logger.info("=" * 80)
            logger.info("STARTING BATCH RE-ENRICHMENT")
            logger.info("=" * 80)
            logger.info("")
            
            success_count = 0
            failure_count = 0
            errors = []
            
            for i, poster_id in enumerate(poster_ids, 1):
                logger.info("")
                logger.info("-" * 80)
                logger.info(f"[{i}/{len(poster_ids)}] Processing poster: {poster_id}")
                logger.info("-" * 80)
                
                success, error = await rerun_enrichment_for_poster(
                    poster_id,
                    db_pool,
                    enrichment_config
                )
                
                if success:
                    success_count += 1
                    logger.info(f"✅ Poster {poster_id} re-enriched successfully")
                else:
                    failure_count += 1
                    errors.append((poster_id, error))
                    logger.error(f"❌ Poster {poster_id} failed: {error}")
            
            # Summary
            logger.info("")
            logger.info("=" * 80)
            logger.info("BATCH RE-ENRICHMENT COMPLETE")
            logger.info("=" * 80)
            logger.info(f"✅ Successfully processed: {success_count}/{len(poster_ids)}")
            logger.info(f"❌ Failed: {failure_count}/{len(poster_ids)}")
            
            if errors:
                logger.info("")
                logger.info("Failed posters:")
                for poster_id, error in errors:
                    logger.info(f"  - {poster_id}: {error}")
            
            return 0 if failure_count == 0 else 1
            
        finally:
            await db_pool.close()
            logger.info("🔌 Database connection closed")
    
    exit_code = asyncio.run(runner())
    sys.exit(exit_code)


if __name__ == '__main__':
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
