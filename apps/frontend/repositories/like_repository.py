"""Repository for user like operations."""

from __future__ import annotations

from typing import Any

import asyncpg

from apps.frontend.constants import MAX_USER_LIKES


class LikeRepository:
    """Database operations for poster likes."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        query = "SELECT * FROM event_likes WHERE user_id = $1 AND poster_id = $2 LIMIT 1"
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, user_id, poster_id)
            return dict(row) if row else None

    async def create_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        query = """
            INSERT INTO event_likes (user_id, poster_id)
            VALUES ($1, $2)
            ON CONFLICT (user_id, poster_id) DO NOTHING
            RETURNING *
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, user_id, poster_id)
            return dict(row) if row else None

    async def toggle_like(self, user_id: str, poster_id: str) -> tuple[bool, dict[str, Any] | None]:
        query = """
            WITH deleted AS (
                DELETE FROM event_likes
                WHERE user_id = $1 AND poster_id = $2
                RETURNING *
            ),
            inserted AS (
                INSERT INTO event_likes (user_id, poster_id)
                SELECT $1, $2
                WHERE NOT EXISTS (SELECT 1 FROM deleted)
                RETURNING *
            )
            SELECT
                CASE
                    WHEN EXISTS (SELECT 1 FROM inserted) THEN true
                    ELSE false
                END AS liked,
                COALESCE(
                    (SELECT row_to_json(inserted) FROM inserted),
                    (SELECT row_to_json(deleted) FROM deleted)
                ) AS like_record
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, user_id, poster_id)
            if not row:
                return False, None
            return bool(row["liked"]), row["like_record"]

    async def delete_like(self, user_id: str, poster_id: str) -> bool:
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                "DELETE FROM event_likes WHERE user_id = $1 AND poster_id = $2",
                user_id,
                poster_id,
            )
            return result == "DELETE 1"

    async def fetch_user_likes(self, user_id: str) -> list[asyncpg.Record]:
        query = """
            SELECT
                p.poster_id,
                p.search_blob,
                el.created_at as liked_at
            FROM event_likes el
            JOIN posters p ON el.poster_id = p.poster_id
            WHERE el.user_id = $1
            ORDER BY el.created_at DESC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, user_id, MAX_USER_LIKES)

    async def fetch_like_count(self, poster_id: str) -> int:
        async with self._pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM event_likes WHERE poster_id = $1",
                poster_id,
            )
            return int(count or 0)

    async def fetch_like_counts(self, poster_ids: list[str]) -> dict[str, int]:
        if not poster_ids:
            return {}

        query = """
            SELECT
                poster_id,
                COUNT(*) AS count
            FROM event_likes
            WHERE poster_id = ANY($1)
            GROUP BY poster_id
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, poster_ids, len(poster_ids))
            return {str(row["poster_id"]): int(row["count"] or 0) for row in rows}

    async def fetch_user_like_ids(self, user_id: str, poster_ids: list[str]) -> set[str]:
        if not poster_ids:
            return set()

        query = """
            SELECT poster_id
            FROM event_likes
            WHERE user_id = $1
                AND poster_id = ANY($2)
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, user_id, poster_ids, len(poster_ids))
            return {str(row["poster_id"]) for row in rows}
