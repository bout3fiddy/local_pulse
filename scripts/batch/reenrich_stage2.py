#!/usr/bin/env python3
"""
Re-run Stage 2 (Pre-Enrichment) for all posters.

This script:
1) Gets all posters from the database
2) Clears Stage 2 data (vision_analysis) - venue disambiguation happens here
3) Re-runs Stage 2 (pre-enrichment) with Google Places for venue resolution
4) Tracks costs per poster

Usage:
    python scripts/reenrich_stage2.py
    python scripts/reenrich_stage2.py --limit 10  # Only process first 10 posters
"""

import argparse
import asyncio
import logging
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.ingestion.core.database import get_database_pool
from apps.enrichment.config import load_config
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def clear_stage2_data(poster_id: str, db_pool):
    """
    Clear Stage 2 enrichment data (vision_analysis).
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    """
    async with db_pool.acquire() as conn:
        # Count what will be deleted
        vision_count = await conn.fetchval(
            "SELECT COUNT(*) FROM vision_analysis WHERE poster_id = $1",
            poster_id
        )
        
        logger.info(f"📊 Current Stage 2 data for poster {poster_id}:")
        logger.info(f"   vision_analysis: {vision_count}")
        
        # Delete Stage 2 data
        logger.info("🗑️  Clearing Stage 2 data...")
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        
        # Also clear venue entities (they're created in Stage 2)
        await conn.execute("DELETE FROM entities WHERE poster_id = $1 AND entity_type = 'venue'", poster_id)
        
        # Reset poster status to trigger Stage 2
        await conn.execute(
            "UPDATE posters SET status = 'pending_pre_enrichment', enriched_at = NULL WHERE poster_id = $1",
            poster_id
        )
        
        logger.info("✅ Stage 2 data cleared")


async def get_all_poster_ids(
    db_pool,
    limit: Optional[int] = None
) -> List[str]:
    """
    Get all poster IDs from database.
    
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param limit: Optional limit on number of posters
    @type limit: Optional[int]
    @return: List of poster UUIDs
    @rtype: List[str]
    """
    async with db_pool.acquire() as conn:
        query = "SELECT poster_id FROM posters ORDER BY created_at DESC"
        
        if limit:
            query += f" LIMIT {limit}"
        
        rows = await conn.fetch(query)
        return [str(row['poster_id']) for row in rows]


async def get_poster_costs(poster_id: str, db_pool) -> Optional[Dict]:
    """
    Get cost breakdown for a poster (Stage 2 only).
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @return: Cost data dict or None
    @rtype: Optional[Dict]
    """
    async with db_pool.acquire() as conn:
        # Get costs from api_call_metrics for Stage 2
        costs = await conn.fetch("""
            SELECT 
                provider,
                SUM(cost_usd) as total_cost,
                COUNT(*) as call_count
            FROM api_call_metrics
            WHERE poster_id = $1 AND stage = 'pre_enrichment'
            GROUP BY provider
        """, poster_id)
        
        if not costs:
            return None
        
        cost_dict = {
            "total": 0.0,
            "by_provider": {}
        }
        
        for row in costs:
            provider = row['provider']
            cost = float(row['total_cost'])
            count = row['call_count']
            cost_dict["by_provider"][provider] = {"cost": cost, "count": count}
            cost_dict["total"] += cost
        
        return cost_dict


async def reenrich_stage2(
    poster_id: str,
    db_pool,
    enrichment_config,
) -> tuple[bool, Optional[str], Optional[Dict]]:
    """
    Re-run Stage 2 (Pre-Enrichment) for a single poster.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param enrichment_config: Enrichment configuration
    @type enrichment_config: WorkerConfig
    @return: Tuple of (success, error_message, cost_data)
    @rtype: Tuple[bool, Optional[str], Optional[Dict]]
    """
    try:
        # Clear Stage 2 data
        await clear_stage2_data(poster_id, db_pool)
        
        # Run Stage 2 (Pre-Enrichment) - venue disambiguation with Google Places
        logger.info("🔄 Running Stage 2 (Pre-Enrichment) - venue disambiguation with Google Places...")
        pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
        
        pre_result = await pre_enricher.process(poster_id)
        
        if not pre_result.success:
            return False, f"Stage 2 failed: {pre_result.error}", None
        
        logger.info(f"✅ Stage 2 complete: {pre_result.processing_time:.2f}s")
        
        # Get cost data
        cost_data = await get_poster_costs(poster_id, db_pool)
        
        return True, None, cost_data
        
    except Exception as e:
        logger.error(f"Error processing poster {poster_id}: {e}", exc_info=True)
        return False, str(e), None


def format_cost(cost: float) -> str:
    """Format cost as currency string."""
    return f"${float(cost):.6f}"


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Re-run Stage 2 (Pre-Enrichment) for all posters",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    parser.add_argument(
        '--limit',
        type=int,
        help='Limit number of posters to process'
    )
    
    parser.add_argument(
        '--poster',
        type=str,
        help='Process only a specific poster by UUID'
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
            logger.info("🔍 Loading configuration...")
            enrichment_config = load_config()
            
            if not enrichment_config.google_places_api_key:
                logger.error("❌ GOOGLE_PLACES_API_KEY not found in configuration!")
                logger.error("   Please set GOOGLE_PLACES_API_KEY in your .env file")
                return 1
            
            logger.info(f"✅ Configuration loaded:")
            logger.info(f"   Google Places: {'✅ Set' if enrichment_config.google_places_api_key else '❌ Missing'}")
            
            # Get poster IDs
            logger.info("")
            logger.info("📋 Fetching poster IDs from database...")
            if args.poster:
                # Process only the specified poster
                poster_ids = [args.poster]
                logger.info(f"🎯 Processing specific poster: {args.poster}")
            else:
                # Get all poster IDs
                poster_ids = await get_all_poster_ids(
                    db_pool,
                    limit=args.limit
                )
            
            if not poster_ids:
                logger.warning("⚠️  No posters found")
                return 0
            
            logger.info(f"✅ Found {len(poster_ids)} poster(s) to process")
            
            if args.dry_run:
                logger.info("🔍 DRY RUN MODE - Would process these posters:")
                for i, poster_id in enumerate(poster_ids, 1):
                    logger.info(f"  {i}. {poster_id}")
                return 0
            
            # Process each poster
            logger.info("")
            logger.info("=" * 80)
            logger.info("STARTING STAGE 2 RE-ENRICHMENT (Google Places)")
            logger.info("=" * 80)
            logger.info("")
            
            success_count = 0
            failure_count = 0
            errors = []
            cost_summary = {
                "total_cost": 0.0,
                "google_places_cost": 0.0,
                "llm_cost": 0.0,
                "poster_costs": []
            }
            
            for i, poster_id in enumerate(poster_ids, 1):
                logger.info("")
                logger.info("-" * 80)
                logger.info(f"[{i}/{len(poster_ids)}] Processing poster: {poster_id}")
                logger.info("-" * 80)
                
                success, error, cost_data = await reenrich_stage2(
                    poster_id,
                    db_pool,
                    enrichment_config,
                )
                
                if success:
                    success_count += 1
                    logger.info(f"✅ Poster {poster_id} Stage 2 completed successfully")
                    
                    if cost_data:
                        total = cost_data["total"]
                        places_cost = cost_data["by_provider"].get("google_places", {}).get("cost", 0.0)
                        llm_cost = cost_data["by_provider"].get("openrouter", {}).get("cost", 0.0)
                        
                        logger.info(f"💰 Costs for this poster:")
                        logger.info(f"   Total: {format_cost(total)}")
                        logger.info(f"   Google Places: {format_cost(places_cost)}")
                        logger.info(f"   LLM: {format_cost(llm_cost)}")
                        
                        cost_summary["total_cost"] += total
                        cost_summary["google_places_cost"] += places_cost
                        cost_summary["llm_cost"] += llm_cost
                        cost_summary["poster_costs"].append({
                            "poster_id": poster_id,
                            "total": total,
                            "places": places_cost,
                            "llm": llm_cost
                        })
                else:
                    failure_count += 1
                    errors.append((poster_id, error))
                    logger.error(f"❌ Poster {poster_id} failed: {error}")
            
            # Summary
            logger.info("")
            logger.info("=" * 80)
            logger.info("STAGE 2 RE-ENRICHMENT COMPLETE")
            logger.info("=" * 80)
            logger.info(f"✅ Successfully processed: {success_count}/{len(poster_ids)}")
            logger.info(f"❌ Failed: {failure_count}/{len(poster_ids)}")
            logger.info("")
            logger.info("💰 COST SUMMARY:")
            logger.info(f"   Total Cost: {format_cost(cost_summary['total_cost'])}")
            logger.info(f"   Google Places Cost: {format_cost(cost_summary['google_places_cost'])}")
            logger.info(f"   LLM Cost: {format_cost(cost_summary['llm_cost'])}")
            logger.info("")
            logger.info("📊 Cost per poster:")
            for pc in cost_summary["poster_costs"]:
                logger.info(f"   {pc['poster_id']}: Total={format_cost(pc['total'])}, "
                          f"Places={format_cost(pc['places'])}, LLM={format_cost(pc['llm'])}")
            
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
    main()
