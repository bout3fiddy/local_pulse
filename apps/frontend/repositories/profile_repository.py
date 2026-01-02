"""Repository for user profile operations."""

from __future__ import annotations

from typing import Any

import asyncpg

# Sentinel value to distinguish "not provided" from "explicitly set to None"
_UNSET = object()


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
        avatar_url: str | None | object = _UNSET,
    ) -> dict[str, Any]:
        """
        Create or update user profile.

        Args:
            user_id: User's unique identifier
            email: User's email address
            display_name: Display name (None keeps existing)
            avatar_url: Avatar URL path. Use _UNSET (default) to keep existing,
                       None to explicitly clear, or a string to set new value.
        """
        # Build dynamic query based on whether avatar_url should be updated
        if avatar_url is _UNSET:
            # Don't touch avatar_url at all
            query = """
                INSERT INTO user_profiles (id, email, display_name, updated_at)
                VALUES ($1, $2, $3, now())
                ON CONFLICT (id) DO UPDATE SET
                    email = $2,
                    display_name = COALESCE($3, user_profiles.display_name),
                    updated_at = now()
                RETURNING *
            """
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(query, user_id, email, display_name)
                return dict(row)
        else:
            # Explicitly set avatar_url (can be None to clear or string to set)
            query = """
                INSERT INTO user_profiles (id, email, display_name, avatar_url, updated_at)
                VALUES ($1, $2, $3, $4, now())
                ON CONFLICT (id) DO UPDATE SET
                    email = $2,
                    display_name = COALESCE($3, user_profiles.display_name),
                    avatar_url = $4,
                    updated_at = now()
                RETURNING *
            """
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(query, user_id, email, display_name, avatar_url)
                return dict(row)
