#!/usr/bin/env python3
"""
Re-enrich future events and compile Pulse Scripts.

This script:
1) Finds posters with events in the future (event_datetime > NOW())
2) Re-runs deep enrichment (updates context doc with Spotify/Google Places)
3) Compiles Pulse Script for each poster

Usage:
    python scripts/batch/reenrich_future_events.py              # Uses staging DB
    python scripts/batch/reenrich_future_events.py --prod       # Uses production DB
    python scripts/batch/reenrich_future_events.py --limit 5    # Process max 5 posters
    python scripts/batch/reenrich_future_events.py --compile-only  # Skip enrichment, just compile
"""

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from apps.enrichment.compiler import PulseScriptCompiler
    from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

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


async def get_future_event_posters(
    db_pool, limit: int = 5
) -> list[dict]:
    """
    Get posters with future events.

    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param limit: Maximum number of posters to return
    @type limit: int
    @return: List of poster dicts with poster_id, event_datetime, title
    @rtype: List[Dict]
    """
    async with db_pool.acquire() as conn:
        query = """
            SELECT DISTINCT ON (p.poster_id)
                p.poster_id,
                e.title,
                e.event_datetime,
                va.context_document IS NOT NULL as has_context_doc
            FROM posters p
            JOIN events e ON p.poster_id = e.poster_id
            LEFT JOIN vision_analysis va ON p.poster_id = va.poster_id
            WHERE e.event_datetime > NOW()
              AND p.status IN ('enriched', 'pre_enriched', 'completed')
            ORDER BY p.poster_id, e.event_datetime ASC
            LIMIT $1
        """
        rows = await conn.fetch(query, limit)
        return [dict(row) for row in rows]




async def process_poster(
    poster: dict,
    db_pool: Any,
    config: Any,
    enrichment_processor: Optional["DeepEnrichmentProcessor"],
    compiler: "PulseScriptCompiler",
    compile_only: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Process a single poster: enrich and compile.

    @param poster: Poster dict with poster_id, title, etc.
    @type poster: dict
    @param db_pool: Database connection pool
    @param config: Worker configuration
    @param enrichment_processor: DeepEnrichmentProcessor instance (None if compile_only)
    @param compiler: PulseScriptCompiler instance
    @param compile_only: If True, skip enrichment
    @type compile_only: bool
    @return: Tuple of (success, error_message)
    @rtype: Tuple[bool, Optional[str]]
    """
    poster_id = str(poster["poster_id"])
    title = poster.get("title", "Untitled")
    
    try:
        # Step 1: Run deep enrichment (updates context doc)
        if not compile_only and enrichment_processor:
            logger.info(f"🔄 Running deep enrichment for: {title}")
            result = await enrichment_processor.process(poster_id, force=True)
            if not result.success:
                return False, f"Deep enrichment failed: {result.error}"
            logger.info(
                f"✅ Enrichment complete: {result.entities_enriched} entities, "
                f"{result.cache_hits} cache hits"
            )
        
        # Step 2: Compile Pulse Script (compiler fetches context doc itself)
        logger.info(f"🧠 Compiling Pulse Script for: {title}")
        result = await compiler.compile(poster_id, force=True)
        if not result.success:
            return False, f"Pulse Script compilation failed: {result.error}"
        
        logger.info(f"✅ Pulse Script compiled ({result.processing_time:.2f}s)")
        
        return True, None
        
    except Exception as e:
        logger.error(f"Error processing poster {poster_id}: {e}", exc_info=True)
        return False, str(e)


def get_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Re-enrich future events and compile Pulse Scripts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum number of posters to process (default: 5)",
    )
    parser.add_argument(
        "--compile-only",
        action="store_true",
        help="Skip enrichment, just compile Pulse Scripts",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually running",
    )
    return parser.parse_args()


async def main():
    args = get_args()
    setup_environment(args.prod)
    
    # Lazy import after environment setup
    from apps.ingestion.core.database import get_database_pool

    logger.info("=" * 80)
    logger.info("RE-ENRICH FUTURE EVENTS AND COMPILE PULSE SCRIPTS")
    logger.info("=" * 80)
    logger.info("")

    db_pool = await get_database_pool()
    try:
        # Lazy imports - must happen AFTER pool creation for pgbouncer compatibility
        from apps.enrichment.compiler import PulseScriptCompiler
        from apps.enrichment.config import load_config
        from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
        
        # Load configuration
        logger.info("🔍 Loading configuration...")
        config = load_config()
        
        # Initialize processors
        enrichment_processor = None
        if not args.compile_only:
            enrichment_processor = DeepEnrichmentProcessor(db_pool, config)
        compiler = PulseScriptCompiler(db_pool, config)
        
        logger.info("✅ Configuration loaded")
        logger.info("")

        # Get future event posters
        logger.info(f"📋 Finding posters with future events (limit: {args.limit})...")
        posters = await get_future_event_posters(db_pool, limit=args.limit)
        
        if not posters:
            logger.warning("⚠️  No future event posters found")
            return 0

        logger.info(f"✅ Found {len(posters)} poster(s) with future events:")
        for i, p in enumerate(posters, 1):
            event_dt = p.get("event_datetime")
            dt_str = event_dt.strftime("%Y-%m-%d %H:%M") if event_dt else "unknown"
            has_ctx = "✓" if p.get("has_context_doc") else "✗"
            logger.info(
                f"  {i}. {p.get('title', 'Untitled')[:50]} | {dt_str} | ctx:{has_ctx}"
            )
        logger.info("")

        if args.dry_run:
            logger.info("🔍 DRY RUN MODE - No changes will be made")
            return 0

        # Process each poster
        logger.info("=" * 80)
        logger.info("PROCESSING POSTERS")
        logger.info("=" * 80)
        
        success_count = 0
        failure_count = 0
        errors = []

        for i, poster in enumerate(posters, 1):
            logger.info("")
            logger.info("-" * 80)
            logger.info(f"[{i}/{len(posters)}] {poster.get('title', 'Untitled')}")
            logger.info(f"Poster ID: {poster['poster_id']}")
            logger.info("-" * 80)

            success, error = await process_poster(
                poster,
                db_pool,
                config,
                enrichment_processor,
                compiler,
                compile_only=args.compile_only,
            )

            if success:
                success_count += 1
                logger.info(f"✅ Successfully processed")
            else:
                failure_count += 1
                errors.append((poster["poster_id"], error))
                logger.error(f"❌ Failed: {error}")

        # Summary
        logger.info("")
        logger.info("=" * 80)
        logger.info("PROCESSING COMPLETE")
        logger.info("=" * 80)
        logger.info(f"✅ Successfully processed: {success_count}/{len(posters)}")
        logger.info(f"❌ Failed: {failure_count}/{len(posters)}")
        
        if errors:
            logger.info("")
            logger.info("Failed posters:")
            for poster_id, error in errors:
                logger.info(f"  - {poster_id}: {error}")

        return 0 if failure_count == 0 else 1

    finally:
        await db_pool.close()
        logger.info("🔌 Database connection closed")


if __name__ == "__main__":
    asyncio.run(main())

