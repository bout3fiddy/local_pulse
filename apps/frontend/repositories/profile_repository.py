"""Repository for user profile operations."""

from __future__ import annotations

from typing import Any

import asyncpg


class ProfileRepository:
    """Database operations for user profiles."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_profile(self, user_id: str) -> dict[str, Any] | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM user_profiles WHERE id = $1 LIMIT 1",
                user_id,
            )
            return dict(row) if row else None

    async def upsert_profile(
        self,
        user_id: str,
        email: str,
        display_name: str | None = None,
        avatar_url: str | None = None,
    ) -> dict[str, Any]:
        query = """
            INSERT INTO user_profiles (id, email, display_name, avatar_url, updated_at)
            VALUES ($1, $2, $3, $4, now())
            ON CONFLICT (id) DO UPDATE SET
                email = $2,
                display_name = COALESCE($3, user_profiles.display_name),
                avatar_url = COALESCE($4, user_profiles.avatar_url),
                updated_at = now()
            RETURNING *
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, user_id, email, display_name, avatar_url)
            return dict(row)
