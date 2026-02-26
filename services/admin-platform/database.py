"""Database access for admin platform analytics."""

from __future__ import annotations

import logging
from typing import TypedDict, cast

from local_pulse.admin_platform.analytics_platform.services.analytics_query_service import (
    AnalyticsQueryService,
)
from local_pulse.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from local_pulse.admin_platform.analytics_platform.services.database_monitor_service import (
    DatabaseMonitorService,
)
from local_pulse.admin_platform.analytics_platform.services.external_ingest_service import (
    ExternalIngestService,
)
from local_pulse.admin_platform.analytics_platform.services.poster_inspector_service import (
    PosterInspectorService,
)
from local_pulse.admin_platform.analytics_platform.services.sync_service import AnalyticsSyncService
from local_pulse.shared.database import (
    AsyncDatabaseFacade,
    DatabasePool,
    PoolConfig,
    ServiceRegistry,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


class _AdminServices(TypedDict):
    analytics: AnalyticsReader
    sync: AnalyticsSyncService
    external_ingest: ExternalIngestService
    poster_inspector: PosterInspectorService
    database_monitor: DatabaseMonitorService


ADMIN_SERVICE_REGISTRY: ServiceRegistry = {
    "analytics": AnalyticsQueryService,
    "sync": AnalyticsSyncService,
    "external_ingest": ExternalIngestService,
    "poster_inspector": PosterInspectorService,
    "database_monitor": DatabaseMonitorService,
}


class AnalyticsDatabase(AsyncDatabaseFacade):
    """Database connection + analytics query service."""

    def __init__(self) -> None:
        super().__init__()
        self._analytics_service: AnalyticsReader | None = None
        self._sync_service: AnalyticsSyncService | None = None
        self._external_ingest_service: ExternalIngestService | None = None
        self._poster_inspector_service: PosterInspectorService | None = None
        self._database_monitor_service: DatabaseMonitorService | None = None

    async def connect(self) -> None:
        await self._connect_pool(
            config=PoolConfig(
                database_url=settings.supabase_database_url,
                min_size=1,
                max_size=5,
                command_timeout=60,
                application_name="local_pulse_admin_platform",
            ),
            pool_factory=DatabasePool,
        )
        services = cast(_AdminServices, self._build_services(ADMIN_SERVICE_REGISTRY))
        self._analytics_service = services["analytics"]
        self._sync_service = services["sync"]
        self._external_ingest_service = services["external_ingest"]
        self._poster_inspector_service = services["poster_inspector"]
        self._database_monitor_service = services["database_monitor"]
        logger.info("✅ Admin platform database connected")

    async def disconnect(self) -> None:
        await self._disconnect_pool()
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
