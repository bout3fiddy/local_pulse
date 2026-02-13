"""Poster repository for ownership and deletion operations."""

from __future__ import annotations

from typing import Any

import asyncpg

from apps.frontend.constants import POSTER_DELETE_QUERIES, POSTER_LOOKUP_LIMIT


class PosterRepository:
    """Repository for poster metadata and delete operations."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_metadata(self, poster_id: str) -> dict[str, Any] | None:
        query = """
            SELECT poster_id, uploaded_by, status, file_path, search_blob
            FROM posters
            WHERE poster_id = $1
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id, POSTER_LOOKUP_LIMIT)
            return dict(row) if row else None

    async def delete_poster(self, poster_id: str) -> bool:
        async with self._pool.acquire() as conn, conn.transaction():
            for query in POSTER_DELETE_QUERIES:
                await conn.execute(query, poster_id)

            result = await conn.execute(
                "DELETE FROM posters WHERE poster_id = $1",
                poster_id,
            )
            return result == "DELETE 1"
