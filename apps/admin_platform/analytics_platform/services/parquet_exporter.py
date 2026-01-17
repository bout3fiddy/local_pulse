"""Parquet export service for analytics."""

from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from google.cloud import storage

from apps.admin_platform.analytics_platform.repositories.telemetry_export_repository import (
    TelemetryExportRepository,
)
from apps.shared.settings import settings


@dataclass
class ParquetExportResult:
    day: dt.date
    raw_events_written: int
    daily_rollups_written: int
    top_queries_written: int
    top_posters_written: int


class ParquetExporter:
    """Exports telemetry data to Parquet and uploads to GCS."""

    def __init__(self, repository: TelemetryExportRepository) -> None:
        self._repository = repository
        self._bucket_name = settings.analytics_parquet_bucket
        self._prefix = settings.analytics_parquet_prefix.strip("/")
        self._local_root = Path(settings.analytics_parquet_local_dir)
        self._local_root.mkdir(parents=True, exist_ok=True)
        self._storage_client: storage.Client | None = None

    async def export_day(self, day: dt.date) -> ParquetExportResult:
        daily_rollups = await self._repository.fetch_daily_rollups(day, day + dt.timedelta(days=1))
        top_queries = await self._repository.fetch_top_queries(day)
        raw_events = await self._repository.fetch_raw_events(day)

        week_start = _week_start_utc(day)
        top_posters = await self._repository.fetch_top_posters_weekly(week_start)

        daily_rollups_written = await self._write_parquet(
            daily_rollups,
            self._local_path("rollups", "daily", f"day={day}", "rollup.parquet"),
        )
        top_queries_written = await self._write_parquet(
            top_queries,
            self._local_path("rollups", "top_queries", f"day={day}", "queries.parquet"),
        )
        raw_events_written = await self._write_parquet(
            raw_events,
            self._local_path("raw", f"day={day}", "events.parquet"),
        )
        top_posters_written = await self._write_parquet(
            top_posters,
            self._local_path(
                "rollups",
                "top_posters",
                f"week_start={week_start}",
                "posters.parquet",
            ),
        )

        await self._upload_if_configured(
            self._local_path("rollups", "daily", f"day={day}", "rollup.parquet")
        )
        await self._upload_if_configured(
            self._local_path("rollups", "top_queries", f"day={day}", "queries.parquet")
        )
        await self._upload_if_configured(self._local_path("raw", f"day={day}", "events.parquet"))
        await self._upload_if_configured(
            self._local_path(
                "rollups",
                "top_posters",
                f"week_start={week_start}",
                "posters.parquet",
            )
        )

        return ParquetExportResult(
            day=day,
            raw_events_written=raw_events_written,
            daily_rollups_written=daily_rollups_written,
            top_queries_written=top_queries_written,
            top_posters_written=top_posters_written,
        )

    async def _write_parquet(self, rows: list[dict], path: Path) -> int:
        if not rows:
            return 0
        path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pylist(rows)
        await asyncio.to_thread(pq.write_table, table, path)
        return table.num_rows

    async def _upload_if_configured(self, path: Path) -> None:
        if not self._bucket_name:
            return
        if not path.exists():
            return
        client = self._get_storage_client()
        bucket = client.bucket(self._bucket_name)
        blob_path = f"{self._prefix}/{path.relative_to(self._local_root)}"
        blob = bucket.blob(blob_path)
        await asyncio.to_thread(blob.upload_from_filename, str(path))

    def _get_storage_client(self) -> storage.Client:
        if not self._storage_client:
            self._storage_client = storage.Client()
        return self._storage_client

    def _local_path(self, *parts: str) -> Path:
        return self._local_root.joinpath(*parts)


def _week_start_utc(day: dt.date) -> dt.date:
    weekday = day.weekday()
    return day - dt.timedelta(days=weekday)
