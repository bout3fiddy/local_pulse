"""Dependency providers for admin analytics routes."""

from __future__ import annotations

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
from local_pulse.admin_platform.database import db


def get_analytics_reader() -> AnalyticsReader:
    return db.analytics()


def get_sync_service() -> AnalyticsSyncService:
    return db.sync()


def get_external_ingest_service() -> ExternalIngestService:
    return db.external_ingest()


def get_poster_inspector_service() -> PosterInspectorService:
    return db.poster_inspector()


def get_database_monitor_service() -> DatabaseMonitorService:
    return db.database_monitor()
