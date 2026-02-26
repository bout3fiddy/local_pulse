"""Tests for shared repository persistence templates."""

from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import AsyncMock

import pytest

from local_pulse.admin_platform.analytics_platform.repositories.persistence_templates import (
    BulkUpsertSpec,
    ReplaceRowsSpec,
    execute_bulk_upsert,
    execute_replace_rows,
    execute_rowcount_upsert,
)


class _AcquireContext:
    def __init__(self, connection: "_FakeConnection") -> None:
        self._connection = connection

    async def __aenter__(self) -> "_FakeConnection":
        return self._connection

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _TransactionContext:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _FakeConnection:
    def __init__(self) -> None:
        self.execute = AsyncMock(return_value="INSERT 0 1")
        self.executemany = AsyncMock(return_value=None)

    def transaction(self) -> _TransactionContext:
        return _TransactionContext()


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection
        self.acquire_calls = 0

    def acquire(self) -> _AcquireContext:
        self.acquire_calls += 1
        return _AcquireContext(self._connection)


@dataclass(frozen=True)
class _Row:
    value: int


def _map_row(row: _Row) -> tuple[object, ...]:
    return (row.value,)


@pytest.mark.asyncio
async def test_execute_bulk_upsert_skips_empty_rows() -> None:
    connection = _FakeConnection()
    pool = _FakePool(connection)
    spec = BulkUpsertSpec(query="INSERT INTO table_name (value) VALUES ($1)")

    count = await execute_bulk_upsert(pool, spec=spec, rows=[], mapper=_map_row)

    assert count == 0
    assert pool.acquire_calls == 0
    connection.executemany.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_bulk_upsert_maps_rows_and_executes() -> None:
    connection = _FakeConnection()
    pool = _FakePool(connection)
    spec = BulkUpsertSpec(query="INSERT INTO table_name (value) VALUES ($1)")
    rows = [_Row(value=1), _Row(value=2)]

    count = await execute_bulk_upsert(pool, spec=spec, rows=rows, mapper=_map_row)

    assert count == 2
    connection.executemany.assert_awaited_once_with(spec.query, [(1,), (2,)])


@pytest.mark.asyncio
async def test_execute_replace_rows_deletes_then_inserts() -> None:
    connection = _FakeConnection()
    pool = _FakePool(connection)
    spec = ReplaceRowsSpec(
        delete_query="DELETE FROM table_name WHERE day = $1",
        insert_query="INSERT INTO table_name (value) VALUES ($1)",
    )
    rows = [_Row(value=3), _Row(value=4)]

    count = await execute_replace_rows(
        pool,
        spec=spec,
        delete_args=("2026-02-24",),
        rows=rows,
        mapper=_map_row,
    )

    assert count == 2
    connection.execute.assert_awaited_once_with(spec.delete_query, "2026-02-24")
    connection.executemany.assert_awaited_once_with(spec.insert_query, [(3,), (4,)])


@pytest.mark.asyncio
async def test_execute_replace_rows_deletes_without_insert_for_empty_rows() -> None:
    connection = _FakeConnection()
    pool = _FakePool(connection)
    spec = ReplaceRowsSpec(
        delete_query="DELETE FROM table_name WHERE day = $1",
        insert_query="INSERT INTO table_name (value) VALUES ($1)",
    )

    count = await execute_replace_rows(
        pool,
        spec=spec,
        delete_args=("2026-02-24",),
        rows=[],
        mapper=_map_row,
    )

    assert count == 0
    connection.execute.assert_awaited_once_with(spec.delete_query, "2026-02-24")
    connection.executemany.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_rowcount_upsert_parses_asyncpg_status() -> None:
    connection = _FakeConnection()
    connection.execute = AsyncMock(return_value="UPDATE 7")
    pool = _FakePool(connection)

    count = await execute_rowcount_upsert(
        pool,
        query="UPDATE table_name SET value = $1",
        args=(1,),
    )

    assert count == 7
    connection.execute.assert_awaited_once_with("UPDATE table_name SET value = $1", 1)
