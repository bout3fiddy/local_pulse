"""Poster repository for ownership and deletion operations."""

from __future__ import annotations

from typing import Any

import asyncpg

from local_pulse.public_runtime.constants import (
    CONFIDENCE_THRESHOLD,
    POSTER_DELETE_QUERIES,
    POSTER_LOOKUP_LIMIT,
)


class PosterRepository:
    """Repository for poster metadata and delete operations."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_metadata(self, poster_id: str) -> dict[str, Any] | None:
        query = """
            SELECT
                p.poster_id,
                p.uploaded_by,
                p.status,
                p.published,
                p.file_path,
                p.search_blob,
                (
                    SELECT ent.google_places::text
                    FROM entities ent
                    WHERE ent.poster_id = p.poster_id
                        AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                        AND (ent.confidence IS NULL OR ent.confidence >= $3)
                    ORDER BY ent.confidence DESC NULLS LAST
                    LIMIT 1
                ) AS venue_google_places_text
            FROM posters p
            WHERE poster_id = $1
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id, POSTER_LOOKUP_LIMIT, CONFIDENCE_THRESHOLD)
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
