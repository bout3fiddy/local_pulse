"""
Backfill structured enrichment for legacy posters.

Recompiles all legacy posters (copywriter_version IS NULL, status = 'compiled')
through the CopywriterAgent to populate structured event/entity fields.

Usage:
    uv run python -m local_pulse.pipeline.migration.backfill_structured_enrichment

Options:
    --dry-run         Show what would be processed without writing
    --batch-size N    Number of posters per batch (default: 10)
    --limit N         Max total posters to process (default: unlimited)
    --poster-id UUID  Process a single poster by ID
"""

import argparse
import asyncio
import logging
import sys
import time

import asyncpg

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import CopywriterAgent
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

FETCH_LEGACY_POSTERS_SQL = """
    SELECT p.poster_id
    FROM posters p
    JOIN vision_analysis v ON v.poster_id = p.poster_id
    WHERE p.status = 'compiled'
      AND p.copywriter_version IS NULL
      AND v.context_document IS NOT NULL
    ORDER BY p.compiled_at DESC NULLS LAST
    LIMIT $1
    OFFSET $2
"""

FETCH_SINGLE_POSTER_SQL = """
    SELECT p.poster_id
    FROM posters p
    JOIN vision_analysis v ON v.poster_id = p.poster_id
    WHERE p.poster_id = $1
      AND v.context_document IS NOT NULL
    LIMIT 1
"""


async def _fetch_batch(
    pool: asyncpg.Pool,
    batch_size: int,
    offset: int,
) -> list[str]:
    """Fetch a batch of legacy poster IDs to backfill."""
    rows = await pool.fetch(FETCH_LEGACY_POSTERS_SQL, batch_size, offset)
    return [str(row["poster_id"]) for row in rows]


async def _backfill_poster(
    agent: CopywriterAgent,
    poster_id: str,
    *,
    dry_run: bool = False,
) -> bool:
    """Backfill a single poster. Returns True on success."""
    if dry_run:
        logger.info("  [dry-run] Would recompile poster_id=%s", poster_id)
        return True

    result = await agent.write(poster_id, force=True)
    if result.success:
        logger.info("  Recompiled poster_id=%s (%.2fs)", poster_id, result.processing_time)
        return True

    logger.warning("  FAILED poster_id=%s: %s", poster_id, result.error)
    return False


async def run_backfill(
    *,
    dry_run: bool = False,
    batch_size: int = 10,
    limit: int | None = None,
    poster_id: str | None = None,
) -> None:
    """Run the structured enrichment backfill."""
    database_url = settings.database_url
    if not database_url:
        logger.error("DATABASE_URL not set")
        sys.exit(1)

    pool = await asyncpg.create_pool(database_url, min_size=2, max_size=5)
    if pool is None:
        logger.error("Failed to create database pool")
        sys.exit(1)

    config = load_config()
    agent = CopywriterAgent(pool, config)

    total_processed = 0
    total_success = 0
    total_failed = 0
    start_time = time.time()

    try:
        if poster_id:
            # Single poster mode
            row = await pool.fetchrow(FETCH_SINGLE_POSTER_SQL, poster_id)
            if not row:
                logger.error("Poster %s not found or has no context_document", poster_id)
                return
            ok = await _backfill_poster(agent, poster_id, dry_run=dry_run)
            total_processed = 1
            total_success = 1 if ok else 0
            total_failed = 0 if ok else 1
        else:
            # Batch mode
            # In normal mode, successfully processed rows get copywriter_version
            # set and drop out of the query, so offset stays at 0.
            # In dry-run mode, rows don't change so we must advance offset.
            # Failed posters are tracked to avoid infinite loops when they
            # remain in the query results without being updated.
            offset = 0
            batch_num = 0
            failed_ids: set[str] = set()
            while True:
                batch = await _fetch_batch(pool, batch_size, offset)
                if not batch:
                    break

                # If all fetched IDs are known failures, we're stuck — stop.
                if not dry_run and all(pid in failed_ids for pid in batch):
                    logger.info(
                        "All %d remaining posters are permanent failures, stopping",
                        len(batch),
                    )
                    break

                batch_num += 1
                logger.info(
                    "Batch %d: processing %d posters (offset=%d)",
                    batch_num,
                    len(batch),
                    offset,
                )

                for pid in batch:
                    if limit is not None and total_processed >= limit:
                        logger.info("Reached limit of %d posters", limit)
                        break

                    if pid in failed_ids:
                        continue

                    ok = await _backfill_poster(agent, pid, dry_run=dry_run)
                    total_processed += 1
                    if ok:
                        total_success += 1
                    else:
                        total_failed += 1
                        failed_ids.add(pid)

                if limit is not None and total_processed >= limit:
                    break

                if dry_run:
                    offset += batch_size

    finally:
        await pool.close()

    elapsed = time.time() - start_time
    logger.info(
        "Backfill complete: %d processed, %d success, %d failed (%.1fs)",
        total_processed,
        total_success,
        total_failed,
        elapsed,
    )


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Backfill structured enrichment for legacy posters"
    )
    parser.add_argument("--dry-run", action="store_true", help="Show what would be processed")
    parser.add_argument("--batch-size", type=int, default=10, help="Posters per batch")
    parser.add_argument("--limit", type=int, default=None, help="Max posters to process")
    parser.add_argument("--poster-id", type=str, default=None, help="Process a single poster")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    asyncio.run(
        run_backfill(
            dry_run=args.dry_run,
            batch_size=args.batch_size,
            limit=args.limit,
            poster_id=args.poster_id,
        )
    )


if __name__ == "__main__":
    main()
