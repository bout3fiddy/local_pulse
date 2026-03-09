"""Repository for user profile operations."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import asyncpg

# Sentinel value to distinguish "not provided" from "explicitly set to None"
_UNSET = object()

_PROFILE_BASE_COLUMNS: tuple[str, ...] = ("id", "email", "display_name")
_PROFILE_TRAILING_COLUMNS: tuple[str, ...] = ("onboarding_prompted_at", "updated_at")
_PROFILE_BASE_UPDATE_ASSIGNMENTS: tuple[str, ...] = (
    "email = $2",
    "display_name = COALESCE($3, user_profiles.display_name)",
)


def _build_upsert_query(*, include_avatar: bool) -> str:
    insert_columns = (
        _PROFILE_BASE_COLUMNS
        + (("avatar_url",) if include_avatar else ())
        + _PROFILE_TRAILING_COLUMNS
    )
    placeholder_count = len(insert_columns) - 1
    placeholders = ", ".join(f"${index}" for index in range(1, placeholder_count + 1))
    onboarding_placeholder = f"${placeholder_count}"

    update_assignments: list[str] = list(_PROFILE_BASE_UPDATE_ASSIGNMENTS)
    if include_avatar:
        update_assignments.append("avatar_url = $4")
    update_assignments.append(
        f"onboarding_prompted_at = COALESCE({onboarding_placeholder}, user_profiles.onboarding_prompted_at)"
    )

    insert_columns_sql = ",\n                    ".join(insert_columns)
    update_assignments_sql = ",\n                    ".join(update_assignments)
    return f"""
                INSERT INTO user_profiles ({insert_columns_sql})
                VALUES ({placeholders}, now())
                ON CONFLICT (id) DO UPDATE SET
                    {update_assignments_sql},
                    updated_at = now()
                RETURNING *
            """


_UPSERT_PROFILE_KEEP_AVATAR_QUERY = _build_upsert_query(include_avatar=False)
_UPSERT_PROFILE_SET_AVATAR_QUERY = _build_upsert_query(include_avatar=True)


def _build_upsert_statement(
    user_id: str,
    email: str,
    display_name: str | None,
    avatar_url: str | None | object,
    onboarding_prompted_at: datetime | None,
) -> tuple[str, Sequence[Any]]:
    if avatar_url is _UNSET:
        return (
            _UPSERT_PROFILE_KEEP_AVATAR_QUERY,
            (user_id, email, display_name, onboarding_prompted_at),
        )

    return (
        _UPSERT_PROFILE_SET_AVATAR_QUERY,
        (user_id, email, display_name, avatar_url, onboarding_prompted_at),
    )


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

    async def update_cities(self, user_id: str, cities: list[str]) -> None:
        """Update the cities preference for a user profile."""
        import json

        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE user_profiles
                SET cities = $2::jsonb, updated_at = now()
                WHERE id = $1
                """,
                user_id,
                json.dumps(cities),
            )

    async def upsert_profile(
        self,
        user_id: str,
        email: str,
        display_name: str | None = None,
        avatar_url: str | None | object = _UNSET,
        onboarding_prompted_at: datetime | None = None,
    ) -> dict[str, Any]:
        """
        Create or update user profile.

        Args:
            user_id: User's unique identifier
            email: User's email address
            display_name: Display name (None keeps existing)
            avatar_url: Avatar URL path. Use _UNSET (default) to keep existing,
                       None to explicitly clear, or a string to set new value.
            onboarding_prompted_at: When onboarding modal was first shown (None keeps existing)
        """
        query, query_args = _build_upsert_statement(
            user_id=user_id,
            email=email,
            display_name=display_name,
            avatar_url=avatar_url,
            onboarding_prompted_at=onboarding_prompted_at,
        )
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, *query_args)
            return dict(row)
