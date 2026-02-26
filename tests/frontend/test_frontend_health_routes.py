"""Tests for frontend health check routes."""

from __future__ import annotations

import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from local_pulse.public_runtime.api.health_routes import health_check

APP_NAME = "Local Pulse"
ERROR_MESSAGE = "db down"
DB_STATUS_CONNECTED = "connected"
DB_STATUS_NO_POOL = "no_pool"


def _build_pool(conn: Any) -> MagicMock:
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return pool


@pytest.mark.asyncio
async def test_health_check_reports_connected_database() -> None:
    conn = AsyncMock()
    conn.fetchval.return_value = 1

    with (
        patch("local_pulse.public_runtime.api.health_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.health_routes.settings.app_name", APP_NAME),
    ):
        payload = await health_check()

    assert payload["status"] == "healthy"
    assert payload["database"] == DB_STATUS_CONNECTED
    assert payload["service"] == APP_NAME


@pytest.mark.asyncio
async def test_health_check_reports_no_pool() -> None:
    with (
        patch("local_pulse.public_runtime.api.health_routes.db.pool", None),
        patch("local_pulse.public_runtime.api.health_routes.settings.app_name", APP_NAME),
    ):
        payload = await health_check()

    assert payload["status"] == "degraded"
    assert payload["database"] == DB_STATUS_NO_POOL


@pytest.mark.asyncio
async def test_health_check_handles_database_error() -> None:
    conn = AsyncMock()
    conn.fetchval = AsyncMock(side_effect=RuntimeError(ERROR_MESSAGE))

    with (
        patch("local_pulse.public_runtime.api.health_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.health_routes.settings.app_name", APP_NAME),
    ):
        payload = await health_check()

    assert payload["status"] == "degraded"
    assert payload["database"].startswith("error:")
