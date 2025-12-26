#!/usr/bin/env python3
"""
Rerun enrichment for a specific poster (or ingest by file path) and show costs.

This script:
1) Optionally ingests a local image file if poster_id is unknown
2) Clears entities, events, vision_analysis, and cost metrics for the poster
3) Runs Stage 2 (pre-enrichment)
4) Runs Stage 3 (deep enrichment)
5) Prints cost breakdown (poster_costs + recent api_call_metrics)

Usage:
    python scripts/cli/rerun_enrichment.py --poster-id <uuid>              # Uses staging DB
    python scripts/cli/rerun_enrichment.py --poster-id <uuid> --prod       # Uses production DB
    python scripts/cli/rerun_enrichment.py --file-path images/new_images/cropped_img_8578.png
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any, Optional

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()


def setup_environment(use_prod: bool) -> None:
    """Configure environment for staging or production database."""
    os.environ['LOCAL_MODE'] = 'true'
    
    if use_prod:
        prod_url = os.getenv('SUPABASE_DATABASE_URL_PROD')
        if not prod_url:
            print("❌ SUPABASE_DATABASE_URL_PROD not found in environment")
            print("   Add it to your .env file to use --prod flag")
            sys.exit(1)
        os.environ['SUPABASE_DATABASE_URL'] = prod_url
        print("🔴 Using PRODUCTION database")
    else:
        print("🟡 Using STAGING database")

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def find_poster_by_file_path(file_path: str, db_pool) -> Optional[str]:
    """
    Find poster by file path (exact or filename match).
    """
    async with db_pool.acquire() as conn:
        poster_id = await conn.fetchval(
            "SELECT poster_id FROM posters WHERE file_path = $1", file_path
        )
        if poster_id:
            return str(poster_id)

        filename = Path(file_path).name
        poster_id = await conn.fetchval(
            "SELECT poster_id FROM posters WHERE file_path LIKE $1", f"%{filename}"
        )
        return str(poster_id) if poster_id else None


async def clear_enrichment_data(poster_id: str, db_pool):
    """
    Clear entities, events, vision_analysis, and cost metrics for the poster.

    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    """
    async with db_pool.acquire() as conn:
        # Count what will be deleted
        entities_count = await conn.fetchval(
            "SELECT COUNT(*) FROM entities WHERE poster_id = $1", poster_id
        )
        events_count = await conn.fetchval(
            "SELECT COUNT(*) FROM events WHERE poster_id = $1", poster_id
        )
        vision_count = await conn.fetchval(
            "SELECT COUNT(*) FROM vision_analysis WHERE poster_id = $1", poster_id
        )

        logger.info(f"📊 Current counts for poster {poster_id}:")
        logger.info(f"   Entities: {entities_count}")
        logger.info(f"   Events: {events_count}")
        vision_count = await conn.fetchval(
            "SELECT COUNT(*) FROM vision_analysis WHERE poster_id = $1", poster_id
        )
        cost_metrics = await conn.fetchval(
            "SELECT COUNT(*) FROM api_call_metrics WHERE poster_id = $1", poster_id
        )

        logger.info(f"   Vision analysis records: {vision_count}")
        logger.info(f"   Cost metrics: {cost_metrics}")

        # Delete in correct order (respecting foreign keys)
        logger.info("🗑️  Deleting cost metrics...")
        await conn.execute("DELETE FROM api_call_metrics WHERE poster_id = $1", poster_id)

        logger.info("🗑️  Deleting poster costs...")
        await conn.execute("DELETE FROM poster_costs WHERE poster_id = $1", poster_id)

        logger.info("🗑️  Deleting entities...")
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)

        logger.info("🗑️  Deleting events...")
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)

        logger.info("🗑️  Deleting vision_analysis...")
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)

        # Reset poster status to rerun
        logger.info("🔄 Resetting poster status to pending_pre_enrichment...")
        await conn.execute(
            "UPDATE posters SET status = 'pending_pre_enrichment', enriched_at = NULL WHERE poster_id = $1",
            poster_id,
        )

        logger.info("✅ Cleared all enrichment data and costs")


async def get_poster_costs(poster_id: str, db_pool) -> Optional[dict[str, Any]]:
    """
    Get cost breakdown for a poster.
    """
    async with db_pool.acquire() as conn:
        cost_summary = await conn.fetchrow(
            """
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
        """,
            poster_id,
        )

        call_metrics = await conn.fetch(
            """
            SELECT
                run_id,
                stage,
                provider,
                model,
                operation,
                tokens_input,
                tokens_output,
                queries_count,
                cost_usd,
                duration_ms,
                success,
                error_message,
                created_at
            FROM api_call_metrics
            WHERE poster_id = $1
            ORDER BY created_at DESC
        """,
            poster_id,
        )

        if not cost_summary:
            return None

        return {"costs": cost_summary, "calls": call_metrics}


async def rerun_enrichment(poster_id: str, db_pool):
    """
    Rerun full enrichment pipeline for a poster.

    @param poster_id: Poster UUID
    @type poster_id: str
    """
    logger.info("=" * 60)
    logger.info(f"RERUNNING ENRICHMENT FOR POSTER: {poster_id}")
    logger.info("=" * 60)

    try:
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

        from apps.enrichment.config import load_config
        from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
        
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

        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
        enricher = DeepEnrichmentProcessor(db_pool, enrichment_config)
        deep_result = await enricher.process(poster_id)

        if not deep_result.success:
            logger.error(f"❌ Stage 3 failed: {deep_result.error}")
            return 1

        logger.info("✅ Stage 3 complete")
        logger.info(f"   Entities stored: {deep_result.entities_enriched}")
        logger.info(f"   Cache hits: {deep_result.cache_hits}, misses: {deep_result.cache_misses}")

        # Step 4: Show costs
        logger.info("")
        logger.info("=" * 60)
        logger.info("STEP 4: COST BREAKDOWN")
        logger.info("=" * 60)

        cost_data = await get_poster_costs(poster_id, db_pool)
        if not cost_data:
            logger.warning("⚠️  No cost data found (costs may not have flushed yet)")
            return 0

        cs = cost_data["costs"]
        calls = cost_data["calls"]

        def fmt_money(val):
            return f"${float(val):.6f}"

        logger.info(f"💰 TOTAL COST: {fmt_money(cs['total_cost_usd'])}")
        logger.info("📊 BREAKDOWN:")
        logger.info(
            f"  LLM         : {fmt_money(cs['llm_cost_usd'])} ({cs['llm_calls_count']} calls, tokens in {cs['tokens_input_total']}, out {cs['tokens_output_total']})"
        )
        logger.info(
            f"  Google CSE  : {fmt_money(cs['cse_cost_usd'])} ({cs['cse_calls_count']} calls)"
        )
        logger.info(
            f"  Google Places: {fmt_money(cs['places_cost_usd'])} ({cs['places_calls_count']} calls)"
        )
        logger.info(
            f"  Firecrawl   : {fmt_money(cs['firecrawl_cost_usd'])} ({cs['firecrawl_calls_count']} calls)"
        )
        logger.info(
            f"  Spotify     : {fmt_money(cs['spotify_cost_usd'])} ({cs['spotify_calls_count']} calls)"
        )
        logger.info(
            f"  Other       : {fmt_money(cs['other_costs_usd'])} ({cs['other_calls_count']} calls)"
        )

        logger.info("")
        logger.info(f"Recent API calls ({len(calls)}):")
        for call in calls[:20]:
            logger.info(
                f"  [{call['stage']}] {call['provider']} {call.get('operation') or ''} "
                f"{fmt_money(call['cost_usd'])} "
                f"tokens({call['tokens_input']}/{call['tokens_output']}), "
                f"queries={call['queries_count']}, "
                f"success={call['success']}"
            )
        if len(calls) > 20:
            logger.info(f"  ... and {len(calls) - 20} more")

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
        # db_pool is managed by caller
        pass


async def ingest_if_needed(file_path: str, db_pool) -> tuple[str, bool]:
    """
    Ingest a local image if it's not already in the database.
    Returns (poster_id, was_ingested_flag).
    """
    poster_id = await find_poster_by_file_path(file_path, db_pool)
    if poster_id:
        return poster_id, False

    image_path = Path(file_path)
    if not image_path.is_absolute():
        image_path = project_root / image_path

    if not image_path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    logger.info(f"📥 Ingesting image: {image_path}")
    from apps.ingestion.api.dependencies import CombinedConfig
    from apps.ingestion.core.combined_processor import CombinedProcessor
    
    config = CombinedConfig()
    processor = CombinedProcessor(db_pool=db_pool, config=config)
    result = await processor.process_image(str(image_path), metadata={})

    if not result.accepted:
        raise RuntimeError(f"Ingestion failed: {result.rejection_reason}")

    return result.poster_id, True


def get_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rerun enrichment for a specific poster (by poster_id or file path)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/cli/rerun_enrichment.py --poster-id <uuid>
  python scripts/cli/rerun_enrichment.py --poster-id <uuid> --prod
  python scripts/cli/rerun_enrichment.py --file-path images/new_images/cropped_img_8578.png
        """,
    )

    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument(
        "--poster-id", dest="poster_id", type=str, help="Poster UUID to rerun enrichment for"
    )
    parser.add_argument(
        "--file-path",
        dest="file_path",
        type=str,
        help="Local file path (ingests if poster not found)",
    )

    return parser.parse_args()


def main():
    args = get_args()

    if not args.poster_id and not args.file_path:
        print("Error: Provide --poster-id or --file-path")
        sys.exit(1)
    
    setup_environment(args.prod)
    
    # Lazy import after environment setup
    from apps.ingestion.core.database import get_database_pool

    async def runner():
        db_pool = await get_database_pool()
        try:
            poster_id = args.poster_id
            if not poster_id and args.file_path:
                poster_id, ingested = await ingest_if_needed(args.file_path, db_pool)
                logger.info(f"✅ Poster ready: {poster_id} (ingested={ingested})")
            await rerun_enrichment(poster_id, db_pool)
        finally:
            await db_pool.close()
            logger.info("🔌 Database connection closed")

    exit_code = asyncio.run(runner())
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
