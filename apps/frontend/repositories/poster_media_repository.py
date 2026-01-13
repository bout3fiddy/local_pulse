"""Poster media repository for event media retrieval."""

from __future__ import annotations

import asyncpg


class PosterMediaRepository:
    """Repository for poster media records."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_for_poster(
        self,
        poster_id: str,
        *,
        limit: int,
    ) -> list[asyncpg.Record]:
        query = """
            SELECT
                id,
                poster_id,
                media_type,
                storage_path,
                preview_path,
                sort_order,
                is_primary,
                width,
                height,
                duration_seconds
            FROM poster_media
            WHERE poster_id = $1
            ORDER BY sort_order ASC, created_at ASC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_id, limit)

    async def fetch_for_posters(
        self,
        poster_ids: list[str],
        *,
        limit_per_poster: int,
    ) -> list[asyncpg.Record]:
        if not poster_ids:
            return []

        query = """
            SELECT
                id,
                poster_id,
                media_type,
                storage_path,
                preview_path,
                sort_order,
                is_primary,
                width,
                height,
                duration_seconds
            FROM (
                SELECT
                    m.*,
                    row_number() OVER (
                        PARTITION BY m.poster_id
                        ORDER BY m.sort_order ASC, m.created_at ASC
                    ) AS rn
                FROM poster_media m
                WHERE m.poster_id = ANY($1::uuid[])
            ) ranked
            WHERE rn <= $2
            ORDER BY poster_id, sort_order ASC, created_at ASC
        """

        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, limit_per_poster)
