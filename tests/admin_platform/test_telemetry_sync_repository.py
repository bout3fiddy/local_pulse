"""Tests for telemetry sync repository."""

from __future__ import annotations

import datetime as dt

import pytest

from apps.admin_platform.analytics_platform.repositories.telemetry_sync_repository import (
    TelemetrySyncRepository,
)


@pytest.mark.asyncio
async def test_mark_finished_uses_upsert_query() -> None:
    repo = TelemetrySyncRepository(pool=None)  # type: ignore[arg-type]
    captured: dict[str, str] = {}

    async def _capture(query: str, params, conn):  # type: ignore[no-untyped-def]
        captured["query"] = query
        return {
            "id": 1,
            "status": "success",
            "started_at": None,
            "finished_at": None,
            "last_success_at": None,
            "requested_by": None,
            "error_message": None,
            "rollup_result": None,
            "parquet_result": None,
            "updated_at": None,
        }

    repo._fetchrow = _capture  # type: ignore[method-assign]

    await repo.mark_finished(
        "success",
        dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
        error_message=None,
        rollup_result=None,
        parquet_result=None,
    )

    assert "ON CONFLICT" in captured["query"]
    assert "::timestamptz" in captured["query"]


@pytest.mark.asyncio
async def test_mark_finished_serializes_json_payloads() -> None:
    repo = TelemetrySyncRepository(pool=None)  # type: ignore[arg-type]
    captured: dict[str, tuple] = {}

    async def _capture(query: str, params, conn):  # type: ignore[no-untyped-def]
        captured["params"] = params
        return {
            "id": 1,
            "status": "success",
            "started_at": None,
            "finished_at": None,
            "last_success_at": None,
            "requested_by": None,
            "error_message": None,
            "rollup_result": None,
            "parquet_result": None,
            "updated_at": None,
        }

    repo._fetchrow = _capture  # type: ignore[method-assign]

    await repo.mark_finished(
        "success",
        dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
        error_message=None,
        rollup_result={"daily_rows": 2},
        parquet_result={"exported": 4},
    )

    rollup_payload = captured["params"][3]
    parquet_payload = captured["params"][4]
    assert isinstance(rollup_payload, str)
    assert isinstance(parquet_payload, str)
