#!/usr/bin/env python3
"""
Batch compile Pulse Scripts for all enriched posters.

This script:
1) Gets all posters with status='enriched' or with context documents
2) Compiles each poster's context document into Pulse Script
3) Stores the compiled Pulse Script to posters.compiled_pulse_script
4) Tracks costs per poster

Usage:
    python scripts/batch/compile_pulse_scripts.py
    python scripts/batch/compile_pulse_scripts.py --limit 10  # Only process first 10
    python scripts/batch/compile_pulse_scripts.py --force     # Recompile all
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Optional

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.enrichment.compiler import PulseScriptCompiler
from apps.enrichment.config import load_config
from apps.ingestion.core.database import get_database_pool

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def get_posters_to_compile(
    db_pool,
    limit: Optional[int] = None,
    force: bool = False,
) -> list[dict]:
    """
    Get posters that need compilation.

    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @param limit: Optional limit on number of posters
    @type limit: Optional[int]
    @param force: If True, include already compiled posters
    @type force: bool
    @return: List of poster dicts with poster_id and context_doc length
    @rtype: List[Dict]
    """
    async with db_pool.acquire() as conn:
        if force:
            # Get all posters with context documents
            query = """
                SELECT p.poster_id, LENGTH(va.context_document) as context_length
                FROM posters p
                JOIN vision_analysis va ON p.poster_id = va.poster_id
                WHERE va.context_document IS NOT NULL
                ORDER BY p.created_at DESC
            """
        else:
            # Get only enriched posters without compiled Pulse Script
            query = """
                SELECT p.poster_id, LENGTH(va.context_document) as context_length
                FROM posters p
                JOIN vision_analysis va ON p.poster_id = va.poster_id
                WHERE va.context_document IS NOT NULL
                  AND (p.compiled_pulse_script IS NULL OR p.status = 'enriched')
                ORDER BY p.created_at DESC
            """

        if limit:
            query += f" LIMIT {limit}"

        rows = await conn.fetch(query)
        return [
            {"poster_id": str(row["poster_id"]), "context_length": row["context_length"]}
            for row in rows
        ]


async def get_poster_compile_cost(poster_id: str, db_pool) -> Optional[dict]:
    """
    Get compile stage cost for a poster.

    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    @return: Cost data dict or None
    @rtype: Optional[Dict]
    """
    async with db_pool.acquire() as conn:
        costs = await conn.fetch(
            """
            SELECT
                provider,
                SUM(cost_usd) as total_cost,
                COUNT(*) as call_count
            FROM api_call_metrics
            WHERE poster_id = $1 AND stage = 'compile'
            GROUP BY provider
        """,
            poster_id,
        )

        if not costs:
            return None

        cost_dict = {"total": 0.0, "by_provider": {}}

        for row in costs:
            provider = row["provider"]
            cost = float(row["total_cost"])
            count = row["call_count"]
            cost_dict["by_provider"][provider] = {"cost": cost, "count": count}
            cost_dict["total"] += cost

        return cost_dict


def format_cost(cost: float) -> str:
    """Format cost as currency string."""
    return f"${float(cost):.6f}"


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Batch compile Pulse Scripts for all enriched posters",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument("--limit", type=int, help="Limit number of posters to process")

    parser.add_argument("--poster", type=str, help="Process only a specific poster by UUID")

    parser.add_argument(
        "--force",
        action="store_true",
        help="Recompile all posters, even if already compiled",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually compiling",
    )

    args = parser.parse_args()

    async def runner():
        db_pool = await get_database_pool()
        try:
            logger.info("🔍 Loading configuration...")
            enrichment_config = load_config()

            if not enrichment_config.openrouter_api_key:
                logger.error("❌ OPENROUTER_API_KEY not found in configuration!")
                return 1

            logger.info("✅ Configuration loaded")

            # Get posters to compile
            logger.info("")
            logger.info("📋 Fetching posters to compile...")

            if args.poster:
                # Process only the specified poster
                posters = [{"poster_id": args.poster, "context_length": 0}]
                logger.info(f"🎯 Processing specific poster: {args.poster}")
            else:
                posters = await get_posters_to_compile(
                    db_pool, limit=args.limit, force=args.force
                )

            if not posters:
                logger.info("✅ No posters need compilation")
                return 0

            logger.info(f"✅ Found {len(posters)} poster(s) to compile")

            if args.dry_run:
                logger.info("🔍 DRY RUN MODE - Would compile these posters:")
                for i, p in enumerate(posters, 1):
                    logger.info(f"  {i}. {p['poster_id']} (context: {p['context_length']} chars)")
                return 0

            # Initialize compiler
            compiler = PulseScriptCompiler(db_pool, enrichment_config)

            # Process each poster
            logger.info("")
            logger.info("=" * 80)
            logger.info("STARTING PULSE SCRIPT COMPILATION")
            logger.info("=" * 80)
            logger.info("")

            success_count = 0
            failure_count = 0
            skip_count = 0
            errors = []
            cost_summary = {"total_cost": 0.0, "poster_costs": []}

            for i, poster_info in enumerate(posters, 1):
                poster_id = poster_info["poster_id"]
                context_length = poster_info["context_length"]

                logger.info("")
                logger.info("-" * 80)
                logger.info(f"[{i}/{len(posters)}] Compiling poster: {poster_id}")
                logger.info(f"   Context length: {context_length} chars")
                logger.info("-" * 80)

                result = await compiler.compile(poster_id, force=args.force)

                if result.success:
                    if result.pulse_script:
                        success_count += 1
                        logger.info(f"✅ Compiled successfully ({len(result.pulse_script)} chars)")
                        logger.info(f"   Processing time: {result.processing_time:.2f}s")

                        # Get cost data
                        cost_data = await get_poster_compile_cost(poster_id, db_pool)
                        if cost_data:
                            logger.info(f"   Cost: {format_cost(cost_data['total'])}")
                            cost_summary["total_cost"] += cost_data["total"]
                            cost_summary["poster_costs"].append(
                                {"poster_id": poster_id, "cost": cost_data["total"]}
                            )
                    else:
                        skip_count += 1
                        logger.info("⏭️  Already compiled (skipped)")
                else:
                    failure_count += 1
                    errors.append((poster_id, result.error))
                    logger.error(f"❌ Compilation failed: {result.error}")

            # Summary
            logger.info("")
            logger.info("=" * 80)
            logger.info("COMPILATION COMPLETE")
            logger.info("=" * 80)
            logger.info(f"✅ Successfully compiled: {success_count}/{len(posters)}")
            logger.info(f"⏭️  Skipped (already compiled): {skip_count}/{len(posters)}")
            logger.info(f"❌ Failed: {failure_count}/{len(posters)}")
            logger.info("")
            logger.info("💰 COST SUMMARY:")
            logger.info(f"   Total Cost: {format_cost(cost_summary['total_cost'])}")

            if cost_summary["poster_costs"]:
                avg_cost = cost_summary["total_cost"] / len(cost_summary["poster_costs"])
                logger.info(f"   Average Cost per Poster: {format_cost(avg_cost)}")
                logger.info("")
                logger.info("📊 Cost per poster:")
                for pc in cost_summary["poster_costs"]:
                    logger.info(f"   {pc['poster_id']}: {format_cost(pc['cost'])}")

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

