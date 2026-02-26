"""Shared persistence templates for admin analytics repositories."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TypeVar

import asyncpg

from local_pulse.admin_platform.analytics_platform.utils.db import parse_rowcount

RowT = TypeVar("RowT")
ValueTuple = tuple[object, ...]
ValueMapper = Callable[[RowT], ValueTuple]


@dataclass(frozen=True)
class BulkUpsertSpec:
    """Query spec for bulk upsert operations."""

    query: str


@dataclass(frozen=True)
class ReplaceRowsSpec:
    """Query spec for delete-then-insert replacement operations."""

    delete_query: str
    insert_query: str


def map_values(rows: Sequence[RowT], mapper: ValueMapper[RowT]) -> list[ValueTuple]:
    """Map typed rows to database value tuples."""

    return [mapper(row) for row in rows]


async def execute_bulk_upsert(
    pool: asyncpg.Pool,
    *,
    spec: BulkUpsertSpec,
    rows: Sequence[RowT],
    mapper: ValueMapper[RowT],
) -> int:
    """Run an executemany upsert and return inserted row count."""

    values = map_values(rows, mapper)
    if not values:
        return 0
    async with pool.acquire() as conn:
        await conn.executemany(spec.query, values)
    return len(values)


async def execute_replace_rows(
    pool: asyncpg.Pool,
    *,
    spec: ReplaceRowsSpec,
    delete_args: Sequence[object],
    rows: Sequence[RowT],
    mapper: ValueMapper[RowT],
) -> int:
    """Run delete + optional insert replacement in a single transaction."""

    values = map_values(rows, mapper)
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(spec.delete_query, *delete_args)
        if values:
            await conn.executemany(spec.insert_query, values)
    return len(values)


async def execute_rowcount_upsert(
    pool: asyncpg.Pool,
    *,
    query: str,
    args: Sequence[object],
) -> int:
    """Execute a statement and parse its asyncpg rowcount status."""

    async with pool.acquire() as conn:
        status = await conn.execute(query, *args)
    return parse_rowcount(status)
