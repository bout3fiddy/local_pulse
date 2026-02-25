"""Shared query execution primitives for analytics services."""

from __future__ import annotations

import datetime as dt
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any, TypeVar

import asyncpg

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


class QueryExecutor:
    """Executes analytics queries with shared error handling and serialization."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch(query, *args)
        except Exception:
            logger.exception("Analytics fetch query failed")
            raise
        return [row_to_dict(row) for row in rows]

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any]:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(query, *args)
        except Exception:
            logger.exception("Analytics fetchrow query failed")
            raise
        if row is None:
            return {}
        return row_to_dict(row)

    async def fetchval(self, query: str, *args: Any) -> Any:
        try:
            async with self._pool.acquire() as conn:
                return await conn.fetchval(query, *args)
        except Exception:
            logger.exception("Analytics fetchval query failed")
            raise

    async def with_connection(self, operation: Callable[[asyncpg.Connection], Awaitable[_T]]) -> _T:
        try:
            async with self._pool.acquire() as conn:
                return await operation(conn)
        except Exception:
            logger.exception("Analytics connection operation failed")
            raise


def row_to_dict(row: asyncpg.Record) -> dict[str, Any]:
    """Normalize asyncpg rows into JSON-serializable dictionaries."""
    result: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, (dt.date, dt.datetime)):
            result[key] = value.isoformat()
        elif isinstance(value, uuid.UUID):
            result[key] = str(value)
        elif isinstance(value, Decimal):
            result[key] = float(value)
        elif key in {"metadata", "labels"} and isinstance(value, str):
            try:
                result[key] = json.loads(value)
            except json.JSONDecodeError:
                result[key] = value
        else:
            result[key] = value
    return result
