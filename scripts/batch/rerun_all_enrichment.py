#!/usr/bin/env python3
"""
Rerun enrichment for ALL posters in the database.

This script:
1) Gets all poster IDs from the database
2) Clears enrichment data for each poster
3) Runs Stage 2 (pre-enrichment) and Stage 3 (deep enrichment)
4) Compiles Pulse Scripts for each poster
5) Shows progress and summary statistics

Usage:
    python scripts/batch/rerun_all_enrichment.py              # Uses staging DB
    python scripts/batch/rerun_all_enrichment.py --prod       # Uses production DB
    python scripts/batch/rerun_all_enrichment.py --limit 10   # Only process first 10 posters
    python scripts/batch/rerun_all_enrichment.py --status enriched  # Only re-enrich already enriched posters
    python scripts/batch/rerun_all_enrichment.py --compile-only  # Skip enrichment, just compile
    python scripts/batch/rerun_all_enrichment.py --skip-compile  # Skip Pulse Script compilation
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from apps.enrichment.compiler import PulseScriptCompiler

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


def get_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rerun enrichment for all posters in the database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/batch/rerun_all_enrichment.py
  python scripts/batch/rerun_all_enrichment.py --prod
  python scripts/batch/rerun_all_enrichment.py --limit 10
  python scripts/batch/rerun_all_enrichment.py --status enriched
  python scripts/batch/rerun_all_enrichment.py --status enriched --limit 5
  python scripts/batch/rerun_all_enrichment.py --compile-only
  python scripts/batch/rerun_all_enrichment.py --skip-compile
        """,
    )

    parser.add_argument("--prod", action="store_true", help="Use production database")
    
    parser.add_argument(
        "--status",
        type=str,
        help='Filter by poster status (e.g., "enriched", "pending_pre_enrichment")',
    )

    parser.add_argument("--limit", type=int, help="Limit number of posters to process")

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually running enrichment",
    )

    parser.add_argument(
        "--compile-only",
        action="store_true",
        help="Skip enrichment, only compile Pulse Scripts",
    )

    parser.add_argument(
        "--skip-compile",
        action="store_true",
        help="Skip Pulse Script compilation (only run enrichment)",
    )

    return parser.parse_args()

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def clear_enrichment_data(poster_id: str, db_pool: Any) -> None:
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
            poster_id,
        )


async def get_all_poster_ids(
    db_pool: Any, status_filter: Optional[str] = None, limit: Optional[int] = None
) -> list[str]:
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
        params: list[Any] = []

        if status_filter:
            query += " WHERE status = $1"
            params.append(status_filter)

        query += " ORDER BY created_at DESC"

        if limit:
            query += f" LIMIT ${len(params) + 1}"
            params.append(limit)

        rows = await conn.fetch(query, *params)
        return [str(row["poster_id"]) for row in rows]


async def rerun_enrichment_for_poster(
    poster_id: str,
    db_pool: Any,
    enrichment_config: Any,
    compiler: Optional["PulseScriptCompiler"] = None,
    compile_only: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Rerun enrichment for a single poster.

    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param enrichment_config: Enrichment configuration
    @type enrichment_config: WorkerConfig
    @param compiler: Optional PulseScriptCompiler instance
    @type compiler: Optional[PulseScriptCompiler]
    @param compile_only: If True, skip enrichment and only compile
    @type compile_only: bool
    @return: Tuple of (success, error_message)
    @rtype: tuple[bool, Optional[str]]
    """
    try:
        if not compile_only:
            # Clear existing enrichment data
            await clear_enrichment_data(poster_id, db_pool)

            # Run Stage 2 (Pre-Enrichment) - lazy import
            from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
            pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
            pre_result = await pre_enricher.process(poster_id)

            if not pre_result.success:
                return False, f"Stage 2 failed: {pre_result.error}"

            # Run Stage 3 (Deep Enrichment) - lazy import
            from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
            deep_enricher = DeepEnrichmentProcessor(db_pool, enrichment_config)
            deep_result = await deep_enricher.process(poster_id)

            if not deep_result.success:
                return False, f"Stage 3 failed: {deep_result.error}"

        # Run Stage 4: Compile Pulse Script
        if compiler:
            logger.info("🧠 Compiling Pulse Script...")
            compile_result = await compiler.compile(poster_id, force=True)
            if not compile_result.success:
                return False, f"Pulse Script compilation failed: {compile_result.error}"
            logger.info(f"✅ Pulse Script compiled ({compile_result.processing_time:.2f}s)")

        return True, None

    except Exception as e:
        logger.error(f"Error processing poster {poster_id}: {e}", exc_info=True)
        return False, str(e)


def main() -> None:
    args = get_args()
    setup_environment(args.prod)
    
    # Lazy import after environment setup
    from apps.ingestion.core.database import get_database_pool

    async def runner() -> int:
        db_pool = await get_database_pool()
        try:
            # Lazy imports after pool creation to avoid pgbouncer issues
            from apps.enrichment.compiler import PulseScriptCompiler
            from apps.enrichment.config import load_config

            # Get all poster IDs
            logger.info("📋 Fetching poster IDs from database...")
            poster_ids = await get_all_poster_ids(
                db_pool, status_filter=args.status, limit=args.limit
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

            # Initialize compiler unless skipping
            compiler: Optional[PulseScriptCompiler] = None
            if not args.skip_compile:
                compiler = PulseScriptCompiler(db_pool, enrichment_config)

            # Process each poster
            logger.info("")
            logger.info("=" * 80)
            if args.compile_only:
                logger.info("STARTING BATCH PULSE SCRIPT COMPILATION")
            elif args.skip_compile:
                logger.info("STARTING BATCH RE-ENRICHMENT (NO COMPILATION)")
            else:
                logger.info("STARTING BATCH RE-ENRICHMENT + COMPILATION")
            logger.info("=" * 80)
            logger.info("")

            success_count = 0
            failure_count = 0
            errors: list[tuple[str, Optional[str]]] = []

            for i, poster_id in enumerate(poster_ids, 1):
                logger.info("")
                logger.info("-" * 80)
                logger.info(f"[{i}/{len(poster_ids)}] Processing poster: {poster_id}")
                logger.info("-" * 80)

                success, error = await rerun_enrichment_for_poster(
                    poster_id,
                    db_pool,
                    enrichment_config,
                    compiler=compiler,
                    compile_only=args.compile_only,
                )

                if success:
                    success_count += 1
                    logger.info(f"✅ Poster {poster_id} processed successfully")
                else:
                    failure_count += 1
                    errors.append((poster_id, error))
                    logger.error(f"❌ Poster {poster_id} failed: {error}")

            # Summary
            logger.info("")
            logger.info("=" * 80)
            logger.info("BATCH PROCESSING COMPLETE")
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


if __name__ == "__main__":
    main()
