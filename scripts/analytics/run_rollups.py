"""Run telemetry rollups and purge old data."""

from __future__ import annotations

import argparse
import asyncio

from local_pulse.admin_platform.analytics_platform.repositories.telemetry_rollup_repository import (
    TelemetryRollupRepository,
)
from local_pulse.admin_platform.analytics_platform.services.rollup_service import TelemetryRollupService
from local_pulse.shared.database import DatabasePool
from local_pulse.shared.settings import settings


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run telemetry rollups")
    parser.add_argument("--days-back", type=int, default=settings.analytics_rollup_days_back)
    parser.add_argument("--top-queries", type=int, default=settings.analytics_top_queries_limit)
    parser.add_argument("--top-posters", type=int, default=settings.analytics_top_posters_limit)
    return parser


async def _run(days_back: int, top_queries: int, top_posters: int) -> None:
    pool_manager = DatabasePool(
        database_url=settings.supabase_database_url,
        min_size=1,
        max_size=5,
        command_timeout=60,
        application_name="analytics_rollup_job",
    )
    await pool_manager.initialize()
    repo = TelemetryRollupRepository(pool_manager.pool)
    service = TelemetryRollupService(repo)

    result = await service.run_daily_rollups(
        days_back=days_back,
        top_queries_limit=top_queries,
        top_posters_limit=top_posters,
    )

    print("rollup_result", result)
    await pool_manager.close()


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    asyncio.run(_run(args.days_back, args.top_queries, args.top_posters))


if __name__ == "__main__":
    main()
