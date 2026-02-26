"""Tests for database monitor classification and guarded fetch helpers."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, Mock

import asyncpg
import pytest

from local_pulse.admin_platform.analytics_platform.services import database_monitor_service


def test_classify_table_uses_declarative_schema_and_prefix_rules() -> None:
    assert database_monitor_service._classify_table("pg_catalog", "x") == "System"
    assert database_monitor_service._classify_table("auth", "users") == "Auth"
    assert database_monitor_service._classify_table("supabase_migrations", "schema_migrations") == (
        "Supabase System"
    )
    assert database_monitor_service._classify_table("internal", "records") == "Internal Schema"
    assert database_monitor_service._classify_table("public", "posters") == "Core"
    assert database_monitor_service._classify_table("public", "search_telemetry") == "Analytics"
    assert database_monitor_service._classify_table("public", "telemetry_events") == "Analytics"
    assert database_monitor_service._classify_table("public", "ops_incidents") == "Ops"
    assert database_monitor_service._classify_table("public", "finance_costs_daily") == "FinOps"
    assert database_monitor_service._classify_table("public", "ga_daily_acquisition") == "Acquisition"
    assert database_monitor_service._classify_table("public", "misc_table") == "Other"


@pytest.mark.asyncio
async def test_fetch_wal_size_success_returns_ok_section() -> None:
    conn = Mock()
    conn.fetchval = AsyncMock(return_value=12)

    value, section = await database_monitor_service._fetch_wal_size(conn)

    assert value == 12
    assert section == {"status": "ok", "error_reason": None}


@pytest.mark.asyncio
async def test_fetch_wal_size_permission_error_returns_guarded_status() -> None:
    conn = Mock()
    conn.fetchval = AsyncMock(side_effect=asyncpg.InsufficientPrivilegeError("denied"))

    value, section = await database_monitor_service._fetch_wal_size(conn)

    assert value is None
    assert section == {"status": "permission_denied", "error_reason": "insufficient_privilege"}


@pytest.mark.asyncio
async def test_fetch_wal_size_function_unavailable_logs_specific_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    conn = Mock()
    conn.fetchval = AsyncMock(side_effect=asyncpg.UndefinedFunctionError("missing"))

    with caplog.at_level(logging.WARNING):
        value, section = await database_monitor_service._fetch_wal_size(conn)

    assert value is None
    assert section == {"status": "permission_denied", "error_reason": "wal_function_unavailable"}
    assert "WAL size query function unavailable." in caplog.messages


@pytest.mark.asyncio
async def test_fetch_storage_buckets_maps_rows_and_returns_ok_status() -> None:
    conn = Mock()
    conn.fetch = AsyncMock(
        return_value=[
            {"bucket_id": "posters", "object_count": "3", "size_bytes": "10"},
            {"bucket_id": "thumbs", "object_count": None, "size_bytes": None},
        ]
    )

    buckets, section = await database_monitor_service._fetch_storage_buckets(conn)

    assert buckets == [
        {"bucket_id": "posters", "object_count": 3, "size_bytes": 10},
        {"bucket_id": "thumbs", "object_count": 0, "size_bytes": 0},
    ]
    assert section == {"status": "ok", "error_reason": None}


@pytest.mark.asyncio
async def test_fetch_storage_buckets_schema_missing_returns_permission_status() -> None:
    conn = Mock()
    conn.fetch = AsyncMock(side_effect=asyncpg.UndefinedTableError("missing"))

    buckets, section = await database_monitor_service._fetch_storage_buckets(conn)

    assert buckets == []
    assert section == {
        "status": "permission_denied",
        "error_reason": "storage_schema_unavailable",
    }
