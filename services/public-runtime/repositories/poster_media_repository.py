"""Poster media repository for event media retrieval."""

from __future__ import annotations

import asyncpg

from local_pulse.shared.poster_media_columns import poster_media_select_columns_sql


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
        query = f"""
            SELECT
                {poster_media_select_columns_sql()}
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

        query = f"""
            SELECT
                {poster_media_select_columns_sql(alias="ranked")}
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
            ORDER BY ranked.poster_id, ranked.sort_order ASC, ranked.created_at ASC
        """

        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, limit_per_poster)
