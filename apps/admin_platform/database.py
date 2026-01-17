"""Database access for admin platform analytics."""

from __future__ import annotations

import logging
from pathlib import Path

import asyncpg

from apps.admin_platform.analytics_platform.services.analytics_query_service import (
    AnalyticsQueryService,
)
from apps.admin_platform.analytics_platform.services.parquet_query_service import (
    ParquetAnalyticsQueryService,
)
from apps.admin_platform.analytics_platform.services.sync_service import AnalyticsSyncService
from apps.shared.database import DatabasePool
from apps.shared.settings import settings

logger = logging.getLogger(__name__)


class AnalyticsDatabase:
    """Database connection + analytics query service."""

    def __init__(self) -> None:
        self.pool: asyncpg.Pool | None = None
        self._db_pool_manager: DatabasePool | None = None
        self._analytics_service: AnalyticsQueryService | ParquetAnalyticsQueryService | None = None
        self._sync_service: AnalyticsSyncService | None = None

    async def connect(self) -> None:
        if not settings.supabase_database_url:
            raise ValueError("SUPABASE_DATABASE_URL not configured")

        self._db_pool_manager = DatabasePool(
            database_url=settings.supabase_database_url,
            min_size=1,
            max_size=5,
            command_timeout=60,
            application_name="local_pulse_admin_platform",
        )
        await self._db_pool_manager.initialize()
        self.pool = self._db_pool_manager.pool
        self._analytics_service = AnalyticsQueryService(self.pool)
        self._sync_service = AnalyticsSyncService(self.pool)

        if settings.analytics_use_parquet:
            parquet_root = Path(settings.analytics_parquet_local_dir)
            parquet_service = ParquetAnalyticsQueryService(parquet_root)
            if parquet_service.has_data():
                self._analytics_service = parquet_service
                logger.info("✅ Admin platform using Parquet/DuckDB")
            else:
                logger.warning(
                    "Analytics parquet enabled but no parquet files found in %s",
                    parquet_root,
                )
        logger.info("✅ Admin platform database connected")

    async def disconnect(self) -> None:
        if self._db_pool_manager:
            await self._db_pool_manager.close()
            self._db_pool_manager = None
        self.pool = None
        self._analytics_service = None
        self._sync_service = None

    def analytics(self) -> AnalyticsQueryService | ParquetAnalyticsQueryService:
        if not self._analytics_service:
            raise RuntimeError("Analytics service not initialized")
        return self._analytics_service

    def sync(self) -> AnalyticsSyncService:
        if not self._sync_service:
            raise RuntimeError("Analytics sync service not initialized")
        return self._sync_service


db = AnalyticsDatabase()
