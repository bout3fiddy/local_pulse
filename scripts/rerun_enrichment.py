"""Re-run enrichment from a specific step for poster(s), reusing earlier artifacts.

Usage:
    uv run python scripts/rerun_enrichment.py --from run_copywriter <poster_id> ...
    uv run python scripts/rerun_enrichment.py --from run_copywriter --all
    uv run python scripts/rerun_enrichment.py --from run_vision --all -c 5
    uv run python scripts/rerun_enrichment.py --list-steps

The executor reuses cached artifacts for all steps before the specified step
and recomputes from that step onwards.
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone

import asyncpg

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.workflow import WORKFLOW_STEP_ORDER, TargetSpec
from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime

DEFAULT_CONCURRENCY = 3

# Map step keys to the TargetSpec revision field(s) that should be bumped.
# Bumping a revision invalidates the artifact cache for that step.
_STEP_REVISION_FIELDS: dict[str, list[str]] = {
    "capture_source_snapshot": ["source_snapshot_revision"],
    "build_scrape_bundle": ["scrape_revision"],
    "run_vision": ["vision_revision"],
    "run_moderation": ["moderation_revision"],
    "extract_event_set": ["vision_revision"],
    "build_context_document": ["context_revision"],
    "resolve_venue": ["venue_revision"],
    "assemble_pre_enrichment_bundle": ["vision_revision", "context_revision"],
    "rank_entity_candidates": ["entity_candidate_revision"],
    "run_provider_result": ["provider_matcher_revision"],
    "merge_resolved_entity": ["merge_revision"],
    "assemble_entity_set": ["merge_revision"],
    "run_copywriter": ["copywriter_prompt_revision"],
    "publish_pre_enrichment": [],
    "publish_deep_enrichment": [],
    "publish_compiled": ["compile_revision"],
}


def _build_spec(from_step: str, reason: str) -> TargetSpec:
    """Build a TargetSpec with bumped revision(s) for the target step."""
    overrides: dict[str, str] = {"recompute_from_step": from_step}
    suffix = f"_rerun_{reason}_{datetime.now(timezone.utc).strftime('%Y%m%d')}"

    fields = _STEP_REVISION_FIELDS.get(from_step, [])
    defaults = TargetSpec()
    for field in fields:
        overrides[field] = getattr(defaults, field) + suffix

    return TargetSpec(**overrides)  # type: ignore[arg-type]


async def rerun_one(
    runtime: WorkflowRuntime,
    spec: TargetSpec,
    poster_id: str,
    sem: asyncio.Semaphore,
) -> tuple[str, bool, str | None]:
    async with sem:
        print(f"  START  {poster_id}")
        result = await runtime.run_sync(poster_id, target_spec=spec, reason="rerun")
        if result.success:
            print(f"  OK     {poster_id}")
            return poster_id, True, None
        print(f"  FAILED {poster_id}: {result.final_error}")
        return poster_id, False, result.final_error


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Re-run enrichment from a specific step",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("poster_ids", nargs="*", help="Poster IDs to re-run")
    parser.add_argument("--from", dest="from_step", help="Step to recompute from")
    parser.add_argument("--all", action="store_true", help="Re-run all compiled posters")
    parser.add_argument("--reason", default="manual", help="Tag for the bumped revision (default: manual)")
    parser.add_argument("-c", "--concurrency", type=int, default=DEFAULT_CONCURRENCY,
                        help=f"Max concurrent runs (default: {DEFAULT_CONCURRENCY})")
    parser.add_argument("--list-steps", action="store_true", help="List available step keys and exit")
    args = parser.parse_args()

    if args.list_steps:
        print("Available steps (in execution order):")
        for i, step in enumerate(WORKFLOW_STEP_ORDER, 1):
            print(f"  {i:2}. {step}")
        return

    if not args.from_step:
        parser.error("--from is required (use --list-steps to see options)")
    if args.from_step not in WORKFLOW_STEP_ORDER:
        parser.error(f"Unknown step '{args.from_step}'. Use --list-steps to see options.")
    if not args.all and not args.poster_ids:
        parser.error("Provide poster IDs or use --all")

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

    spec = _build_spec(args.from_step, args.reason)
    step_idx = WORKFLOW_STEP_ORDER.index(args.from_step)
    recomputed = list(WORKFLOW_STEP_ORDER[step_idx:])
    reused = list(WORKFLOW_STEP_ORDER[:step_idx])
    print(f"Reusing:     {', '.join(reused) if reused else '(none — full rerun)'}")
    print(f"Recomputing: {', '.join(recomputed)}")
    print()

    runtime = WorkflowRuntime(db_pool=db_pool, config=config)
    sem = asyncio.Semaphore(args.concurrency)

    try:
        print(f"Processing {len(poster_ids)} poster(s) (concurrency={args.concurrency})")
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
