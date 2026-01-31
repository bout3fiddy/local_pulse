"""Repository for poster media records."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import asyncpg


@dataclass(frozen=True)
class PosterMediaInsert:
    poster_id: str
    media_type: str
    storage_path: str
    preview_path: str | None
    sort_order: int
    is_primary: bool
    width: int | None
    height: int | None
    duration_seconds: float | None


@dataclass(frozen=True)
class PosterMediaRepository:
    db_pool: asyncpg.Pool

    async def insert_media(
        self,
        items: Iterable[PosterMediaInsert],
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        rows = list(items)
        if not rows:
            return

        query = """
            INSERT INTO poster_media (
                poster_id,
                media_type,
                storage_path,
                preview_path,
                sort_order,
                is_primary,
                width,
                height,
                duration_seconds
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        """

        values = [
            (
                item.poster_id,
                item.media_type,
                item.storage_path,
                item.preview_path,
                item.sort_order,
                item.is_primary,
                item.width,
                item.height,
                item.duration_seconds,
            )
            for item in rows
        ]

        if conn is None:
            async with self.db_pool.acquire() as conn_ctx:
                await conn_ctx.executemany(query, values)
            return

        await conn.executemany(query, values)
