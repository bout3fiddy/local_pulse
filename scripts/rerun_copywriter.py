"""Re-run the copywriter step for specific poster(s) using existing artifacts.

Usage:
    uv run python scripts/rerun_copywriter.py <poster_id> [poster_id ...]
    uv run python scripts/rerun_copywriter.py --all          # all compiled posters
    uv run python scripts/rerun_copywriter.py --all -c 5     # concurrency of 5

This constructs a TargetSpec with a bumped copywriter_prompt_revision and
recompute_from_step="run_copywriter", then runs the workflow.
All steps before the copywriter reuse their cached artifacts.
"""

import argparse
import asyncio
import sys

import asyncpg

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.workflow import TargetSpec
from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime

DEFAULT_CONCURRENCY = 3


async def rerun_one(
    runtime: WorkflowRuntime,
    spec: TargetSpec,
    poster_id: str,
    sem: asyncio.Semaphore,
) -> tuple[str, bool, str | None]:
    async with sem:
        print(f"  START  {poster_id}")
        result = await runtime.run_sync(poster_id, target_spec=spec, reason="prompt_fix")
        if result.success:
            print(f"  OK     {poster_id}")
            return poster_id, True, None
        print(f"  FAILED {poster_id}: {result.final_error}")
        return poster_id, False, result.final_error


async def main() -> None:
    parser = argparse.ArgumentParser(description="Re-run copywriter for poster(s)")
    parser.add_argument("poster_ids", nargs="*", help="Poster IDs to re-run")
    parser.add_argument("--all", action="store_true", help="Re-run all compiled posters")
    parser.add_argument("-c", "--concurrency", type=int, default=DEFAULT_CONCURRENCY,
                        help=f"Max concurrent LLM calls (default: {DEFAULT_CONCURRENCY})")
    args = parser.parse_args()

    if not args.all and not args.poster_ids:
        parser.print_help()
        sys.exit(1)

    config = load_config()
    pool_size = max(2, args.concurrency + 1)
    db_pool = await asyncpg.create_pool(config.database_url, min_size=1, max_size=pool_size)
    assert db_pool is not None

    if args.all:
        rows = await db_pool.fetch("SELECT poster_id FROM posters WHERE status = 'compiled'")
        poster_ids = [str(r["poster_id"]) for r in rows]
        print(f"Found {len(poster_ids)} compiled posters")
    else:
        poster_ids = args.poster_ids

    if not poster_ids:
        print("No posters to process.")
        await db_pool.close()
        return

    if args.concurrency < 1:
        print("Error: concurrency must be >= 1")
        await db_pool.close()
        sys.exit(1)

    runtime = WorkflowRuntime(db_pool=db_pool, config=config)
    spec = TargetSpec(
        copywriter_prompt_revision="structured_copywriter_v2_no_markdown",
        recompute_from_step="run_copywriter",
    )
    sem = asyncio.Semaphore(args.concurrency)

    try:
        print(f"Re-running copywriter for {len(poster_ids)} poster(s) (concurrency={args.concurrency})")
        results = await asyncio.gather(
            *(rerun_one(runtime, spec, pid, sem) for pid in poster_ids),
        )
        ok = sum(1 for _, success, _ in results if success)
        failed = sum(1 for _, success, _ in results if not success)
        print(f"\nDone: {ok} succeeded, {failed} failed")
    finally:
        await runtime.close()
        await db_pool.close()


if __name__ == "__main__":
    asyncio.run(main())
