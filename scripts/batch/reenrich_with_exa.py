#!/usr/bin/env python3
"""
Re-enrich all posters with Exa search provider.

This script:
1) Gets all enriched posters from the database
2) Clears both Stage 2 (vision_analysis) and Stage 3 (entities, events, cost metrics) data
3) Re-runs Stage 2 (pre-enrichment) - venue disambiguation with Google Places (always)
4) Re-runs Stage 3 (deep enrichment) - entity enrichment with ExaExtractor if WEB_SEARCH_PROVIDER=exa
5) Tracks costs per poster and shows detailed breakdown
6) Provides summary statistics

Usage:
    python scripts/reenrich_with_exa.py
    python scripts/reenrich_with_exa.py --limit 10  # Only process first 10 posters
    python scripts/reenrich_with_exa.py --status enriched  # Only re-enrich already enriched posters
    python scripts/reenrich_with_exa.py --force  # Force re-enrichment, bypass entity cache
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"
# Ensure Exa is the provider
os.environ["WEB_SEARCH_PROVIDER"] = "exa"

from apps.ingestion.core.database import get_database_pool
from apps.enrichment.config import load_config
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def clear_entity_cache_for_poster(poster_id: str, db_pool):
    """
    Clear entity cache entries that might have been created with bugs.
    This forces re-enrichment with fixed code.
    
    Uses vision_analysis to find entities that were detected, so it works
    even if entities table was cleared.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    """
    async with db_pool.acquire() as conn:
        # Get entities from vision_analysis to find cache entries
        vision = await conn.fetchrow(
            "SELECT vision_result FROM vision_analysis WHERE poster_id = $1",
            poster_id
        )
        
        if not vision or not vision['vision_result']:
            logger.info("   No vision data found, skipping cache clear")
            return
        
        import json
        vision_data = json.loads(vision['vision_result'])
        entities = vision_data.get('entities', [])
        
        if not entities:
            logger.info("   No entities in vision data, skipping cache clear")
            return
        
        cleared_count = 0
        for entity in entities:
            normalized_name = entity.get('name', '').lower().strip()
            entity_type = entity.get('entity_type', '')
            
            if not normalized_name or not entity_type:
                continue
            
            # Clear cache for this entity (all regions)
            result = await conn.execute(
                "DELETE FROM entity_cache WHERE normalized_name = $1 AND entity_type = $2",
                normalized_name,
                entity_type
            )
            if result != "DELETE 0":
                cleared_count += 1
                logger.info(f"   Cleared cache for: {entity.get('name')} ({entity_type})")
        
        if cleared_count > 0:
            logger.info(f"✅ Cleared {cleared_count} entity cache entries")
        else:
            logger.info("   No cache entries found to clear")


async def clear_stages_2_and_3(poster_id: str, db_pool, clear_cache: bool = True):
    """
    Clear both Stage 2 and Stage 3 enrichment data.
    
    Stage 2: vision_analysis (venue disambiguation happens here)
    Stage 3: entities, events, cost metrics
    
    Optionally clears entity cache to force re-enrichment.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param clear_cache: Whether to clear entity cache
    @type clear_cache: bool
    """
    async with db_pool.acquire() as conn:
        # Count what will be deleted
        vision_count = await conn.fetchval(
            "SELECT COUNT(*) FROM vision_analysis WHERE poster_id = $1",
            poster_id
        )
        entities_count = await conn.fetchval(
            "SELECT COUNT(*) FROM entities WHERE poster_id = $1",
            poster_id
        )
        events_count = await conn.fetchval(
            "SELECT COUNT(*) FROM events WHERE poster_id = $1",
            poster_id
        )
        cost_metrics = await conn.fetchval(
            "SELECT COUNT(*) FROM api_call_metrics WHERE poster_id = $1",
            poster_id
        )
        
        logger.info(f"📊 Current data for poster {poster_id}:")
        logger.info(f"   Stage 2 (vision_analysis): {vision_count}")
        logger.info(f"   Stage 3 (entities): {entities_count}")
        logger.info(f"   Stage 3 (events): {events_count}")
        logger.info(f"   Stage 3 (cost metrics): {cost_metrics}")
        
        # Clear entity cache first if requested
        if clear_cache:
            logger.info("🗑️  Clearing entity cache...")
            await clear_entity_cache_for_poster(poster_id, db_pool)
        
        # Delete in correct order (respecting foreign keys)
        logger.info("🗑️  Clearing Stage 2 and Stage 3 data...")
        
        # Stage 3 first (entities reference vision_analysis)
        await conn.execute("DELETE FROM api_call_metrics WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM poster_costs WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        
        # Stage 2 (vision_analysis)
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        
        # Reset poster status to trigger Stage 2 and Stage 3
        await conn.execute(
            "UPDATE posters SET status = 'pending_pre_enrichment', enriched_at = NULL WHERE poster_id = $1",
            poster_id
        )
        
        logger.info("✅ Stage 2 and Stage 3 data cleared")


async def get_all_poster_ids(
    db_pool,
    status_filter: Optional[str] = None,
    limit: Optional[int] = None
) -> List[str]:
    """
    Get all poster IDs from database.
    
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param status_filter: Optional status filter (e.g., 'enriched', 'pending_deep_enrichment')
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


async def get_poster_costs(poster_id: str, db_pool) -> Optional[Dict]:
    """
    Get cost breakdown for a poster.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @return: Cost data dict or None
    @rtype: Optional[Dict]
    """
    async with db_pool.acquire() as conn:
        cost_summary = await conn.fetchrow("""
            SELECT 
                total_cost_usd,
                llm_cost_usd,
                cse_cost_usd,
                places_cost_usd,
                firecrawl_cost_usd,
                spotify_cost_usd,
                other_costs_usd,
                tokens_input_total,
                tokens_output_total,
                llm_calls_count,
                cse_calls_count,
                places_calls_count,
                firecrawl_calls_count,
                spotify_calls_count,
                other_calls_count,
                last_run_id,
                last_updated
            FROM poster_costs
            WHERE poster_id = $1
        """, poster_id)
        
        # Get Exa-specific costs from api_call_metrics
        exa_calls = await conn.fetch("""
            SELECT 
                SUM(cost_usd) as total_cost,
                COUNT(*) as call_count
            FROM api_call_metrics
            WHERE poster_id = $1 AND provider = 'exa'
        """, poster_id)
        
        exa_cost = float(exa_calls[0]['total_cost']) if exa_calls and exa_calls[0]['total_cost'] else 0.0
        exa_call_count = exa_calls[0]['call_count'] if exa_calls and exa_calls[0]['total_cost'] else 0
        
        if not cost_summary:
            return None
        
        return {
            "costs": cost_summary,
            "exa_cost": exa_cost,
            "exa_call_count": exa_call_count
        }


async def reenrich_poster_with_exa(
    poster_id: str,
    db_pool,
    enrichment_config,
    run_stage2: bool = True,
    force: bool = False
) -> Tuple[bool, Optional[str], Optional[Dict]]:
    """
    Re-enrich a single poster with Exa (Stage 2 and Stage 3).
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param enrichment_config: Enrichment configuration
    @type enrichment_config: WorkerConfig
    @param run_stage2: Whether to run Stage 2 (pre-enrichment) - always True for full re-enrichment
    @type run_stage2: bool
    @param force: If True, bypass cache and force re-enrichment
    @type force: bool
    @return: Tuple of (success, error_message, cost_data)
    @rtype: Tuple[bool, Optional[str], Optional[Dict]]
    """
    try:
        # Clear both Stage 2 and Stage 3 data and entity cache
        await clear_stages_2_and_3(poster_id, db_pool, clear_cache=True)
        
        # Run Stage 2 (Pre-Enrichment) - venue disambiguation happens here
        if run_stage2:
            logger.info("🔄 Running Stage 2 (Pre-Enrichment) - venue disambiguation...")
            pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
            
            # Verify provider for Stage 2
            web_search_provider = os.getenv("WEB_SEARCH_PROVIDER", "exa").lower()
            logger.info(f"🔍 Stage 2 provider: {web_search_provider}")
            if web_search_provider == "exa":
                logger.info("   Using ExaVenueExtractor for venue resolution")
            else:
                logger.info("   Using GooglePlacesExtractor for venue resolution")
            
            pre_result = await pre_enricher.process(poster_id)
            
            if not pre_result.success:
                return False, f"Stage 2 failed: {pre_result.error}", None
            
            logger.info(f"✅ Stage 2 complete: {pre_result.processing_time:.2f}s")
        
        # Run Stage 3 (Deep Enrichment) - entity enrichment
        logger.info("🔄 Running Stage 3 (Deep Enrichment)...")
        deep_enricher = DeepEnrichmentProcessor(db_pool, enrichment_config)
        
        # Verify Exa is being used for Stage 3
        if deep_enricher.web_search_extractor:
            provider_name = deep_enricher.web_search_extractor.provider_name
            logger.info(f"🔍 Stage 3 provider: {provider_name}")
            web_search_provider = os.getenv("WEB_SEARCH_PROVIDER", "exa").lower()
            if web_search_provider == "exa" and provider_name != "exa":
                logger.warning(f"⚠️  WARNING: Expected 'exa' but got '{provider_name}'. Check WEB_SEARCH_PROVIDER env var.")
        else:
            logger.warning("⚠️  WARNING: No web search extractor available!")
        
        deep_result = await deep_enricher.process(poster_id, force=force)
        
        if not deep_result.success:
            return False, f"Stage 3 failed: {deep_result.error}", None
        
        logger.info(f"✅ Stage 3 complete: {deep_result.processing_time:.2f}s")
        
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
        description="Re-enrich all posters with Exa search provider",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/reenrich_with_exa.py
  python scripts/reenrich_with_exa.py --limit 10
  python scripts/reenrich_with_exa.py --status enriched
  python scripts/reenrich_with_exa.py --status enriched --limit 5
  python scripts/reenrich_with_exa.py --force  # Force re-enrichment, bypass cache
        """
    )
    
    parser.add_argument(
        '--status',
        type=str,
        default=None,
        help='Filter by poster status (default: None - process all posters)'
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
    
    parser.add_argument(
        '--force',
        action='store_true',
        help='Force re-enrichment: bypass entity cache and update existing data'
    )
    
    args = parser.parse_args()
    
    async def runner():
        db_pool = await get_database_pool()
        try:
            # Verify Exa configuration
            logger.info("🔍 Verifying Exa configuration...")
            enrichment_config = load_config()
            
            if not enrichment_config.exa_api_key:
                logger.error("❌ EXA_API_KEY not found in configuration!")
                logger.error("   Please set EXA_API_KEY in your .env file")
                return 1
            
            provider = os.getenv("WEB_SEARCH_PROVIDER", "exa")
            logger.info(f"✅ Configuration loaded:")
            logger.info(f"   WEB_SEARCH_PROVIDER: {provider}")
            logger.info(f"   EXA_API_KEY: {'✅ Set' if enrichment_config.exa_api_key else '❌ Missing'}")
            
            # Get all poster IDs
            logger.info("")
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
            
            # Process each poster
            logger.info("")
            logger.info("=" * 80)
            web_search_provider = os.getenv("WEB_SEARCH_PROVIDER", "exa").lower()
            force_mode = "FORCE MODE (bypassing cache)" if args.force else "NORMAL MODE"
            logger.info(f"STARTING RE-ENRICHMENT (WEB_SEARCH_PROVIDER={web_search_provider}, {force_mode})")
            logger.info("=" * 80)
            logger.info("")
            
            success_count = 0
            failure_count = 0
            errors = []
            cost_summary = {
                "total_cost": 0.0,
                "exa_cost": 0.0,
                "llm_cost": 0.0,
                "other_cost": 0.0,
                "poster_costs": []
            }
            
            for i, poster_id in enumerate(poster_ids, 1):
                logger.info("")
                logger.info("-" * 80)
                logger.info(f"[{i}/{len(poster_ids)}] Processing poster: {poster_id}")
                logger.info("-" * 80)
                
                success, error, cost_data = await reenrich_poster_with_exa(
                    poster_id,
                    db_pool,
                    enrichment_config,
                    run_stage2=True  # Always run Stage 2 for full re-enrichment
                )
                
                if success:
                    success_count += 1
                    logger.info(f"✅ Poster {poster_id} re-enriched successfully")
                    
                    if cost_data:
                        costs = cost_data["costs"]
                        exa_cost = cost_data["exa_cost"]
                        exa_calls = cost_data["exa_call_count"]
                        
                        total = float(costs['total_cost_usd'])
                        llm = float(costs['llm_cost_usd'])
                        other = float(costs['other_costs_usd'])
                        
                        logger.info(f"💰 Costs for this poster:")
                        logger.info(f"   Total: {format_cost(total)}")
                        logger.info(f"   Exa: {format_cost(exa_cost)} ({exa_calls} calls)")
                        logger.info(f"   LLM: {format_cost(llm)}")
                        logger.info(f"   Other: {format_cost(other)}")
                        
                        cost_summary["total_cost"] += total
                        cost_summary["exa_cost"] += exa_cost
                        cost_summary["llm_cost"] += llm
                        cost_summary["other_cost"] += other
                        cost_summary["poster_costs"].append({
                            "poster_id": poster_id,
                            "total": total,
                            "exa": exa_cost,
                            "llm": llm,
                            "other": other
                        })
                else:
                    failure_count += 1
                    errors.append((poster_id, error))
                    logger.error(f"❌ Poster {poster_id} failed: {error}")
            
            # Summary
            logger.info("")
            logger.info("=" * 80)
            logger.info("RE-ENRICHMENT COMPLETE")
            logger.info("=" * 80)
            logger.info(f"✅ Successfully processed: {success_count}/{len(poster_ids)}")
            logger.info(f"❌ Failed: {failure_count}/{len(poster_ids)}")
            logger.info("")
            logger.info("💰 COST SUMMARY:")
            logger.info(f"   Total Cost: {format_cost(cost_summary['total_cost'])}")
            logger.info(f"   Exa Cost: {format_cost(cost_summary['exa_cost'])}")
            logger.info(f"   LLM Cost: {format_cost(cost_summary['llm_cost'])}")
            logger.info(f"   Other Costs: {format_cost(cost_summary['other_cost'])}")
            logger.info("")
            logger.info("📊 Cost per poster:")
            for pc in cost_summary["poster_costs"]:
                logger.info(f"   {pc['poster_id']}: Total={format_cost(pc['total'])}, "
                          f"Exa={format_cost(pc['exa'])}, LLM={format_cost(pc['llm'])}, "
                          f"Other={format_cost(pc['other'])}")
            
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
