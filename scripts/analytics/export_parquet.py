"""Export telemetry data to Parquet and upload to GCS."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt

from apps.admin_platform.analytics_platform.repositories.telemetry_export_repository import (
    TelemetryExportRepository,
)
from apps.admin_platform.analytics_platform.services.parquet_exporter import ParquetExporter
from apps.shared.database import DatabasePool
from apps.shared.settings import settings


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export telemetry to parquet")
    parser.add_argument("--day", type=str, default=None, help="YYYY-MM-DD (defaults to yesterday)")
    return parser


def _parse_day(value: str | None) -> dt.date:
    if value:
        return dt.date.fromisoformat(value)
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).date()


async def _run(day: dt.date) -> None:
    pool_manager = DatabasePool(
        database_url=settings.supabase_database_url,
        min_size=1,
        max_size=5,
        command_timeout=60,
        application_name="analytics_parquet_export",
    )
    await pool_manager.initialize()
    repo = TelemetryExportRepository(pool_manager.pool)
    exporter = ParquetExporter(repo)
    result = await exporter.export_day(day)
    print("parquet_export", result)
    await pool_manager.close()


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    asyncio.run(_run(_parse_day(args.day)))


if __name__ == "__main__":
    main()
