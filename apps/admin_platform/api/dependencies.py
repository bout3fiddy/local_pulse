"""Dependency providers for admin analytics routes."""

from __future__ import annotations

from apps.admin_platform.analytics_platform.services.analytics_reader import AnalyticsReader
from apps.admin_platform.analytics_platform.services.sync_service import AnalyticsSyncService
from apps.admin_platform.database import db


def get_analytics_reader() -> AnalyticsReader:
    return db.analytics()


def get_sync_service() -> AnalyticsSyncService:
    return db.sync()
