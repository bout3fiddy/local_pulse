"""Database access for admin platform analytics."""

from __future__ import annotations

import logging

import asyncpg

from apps.admin_platform.analytics_platform.services.analytics_query_service import (
    AnalyticsQueryService,
)
from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from apps.admin_platform.analytics_platform.services.database_monitor_service import (
    DatabaseMonitorService,
)
from apps.admin_platform.analytics_platform.services.external_ingest_service import (
    ExternalIngestService,
)
from apps.admin_platform.analytics_platform.services.poster_inspector_service import (
    PosterInspectorService,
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
        self._analytics_service: AnalyticsReader | None = None
        self._sync_service: AnalyticsSyncService | None = None
        self._external_ingest_service: ExternalIngestService | None = None
        self._poster_inspector_service: PosterInspectorService | None = None
        self._database_monitor_service: DatabaseMonitorService | None = None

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
        self._external_ingest_service = ExternalIngestService(self.pool)
        self._poster_inspector_service = PosterInspectorService(self.pool)
        self._database_monitor_service = DatabaseMonitorService(self.pool)
        logger.info("✅ Admin platform database connected")

    async def disconnect(self) -> None:
        if self._db_pool_manager:
            await self._db_pool_manager.close()
            self._db_pool_manager = None
        self.pool = None
        self._analytics_service = None
        self._sync_service = None
        self._external_ingest_service = None
        self._poster_inspector_service = None
        self._database_monitor_service = None

    def analytics(self) -> AnalyticsReader:
        if not self._analytics_service:
            raise RuntimeError("Analytics service not initialized")
        return self._analytics_service

    def sync(self) -> AnalyticsSyncService:
        if not self._sync_service:
            raise RuntimeError("Analytics sync service not initialized")
        return self._sync_service

    def external_ingest(self) -> ExternalIngestService:
        if not self._external_ingest_service:
            raise RuntimeError("External ingest service not initialized")
        return self._external_ingest_service

    def poster_inspector(self) -> PosterInspectorService:
        if not self._poster_inspector_service:
            raise RuntimeError("Poster inspector service not initialized")
        return self._poster_inspector_service

    def database_monitor(self) -> DatabaseMonitorService:
        if not self._database_monitor_service:
            raise RuntimeError("Database monitor service not initialized")
        return self._database_monitor_service


db = AnalyticsDatabase()
