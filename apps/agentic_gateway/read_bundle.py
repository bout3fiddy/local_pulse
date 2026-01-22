from __future__ import annotations

from typing import Any

import asyncpg


def _record_to_dict(record: asyncpg.Record) -> dict[str, Any]:
    return {k: record.get(k) for k in record}


async def read_poster_bundle(pool: asyncpg.Pool, *, poster_id: str) -> dict[str, Any]:
    async with pool.acquire() as conn:
        poster = await conn.fetchrow("SELECT * FROM posters WHERE poster_id = $1", poster_id)
        if not poster:
            raise ValueError(f"Poster not found: {poster_id}")

        poster_media = await conn.fetch(
            "SELECT * FROM poster_media WHERE poster_id = $1 ORDER BY sort_order ASC", poster_id
        )
        vision = await conn.fetchrow(
            "SELECT * FROM vision_analysis WHERE poster_id = $1", poster_id
        )
        events = await conn.fetch(
            "SELECT * FROM events WHERE poster_id = $1 ORDER BY event_id ASC", poster_id
        )
        entities = await conn.fetch(
            "SELECT * FROM entities WHERE poster_id = $1 ORDER BY entity_type ASC, name ASC",
            poster_id,
        )

    return {
        "poster": _record_to_dict(poster),
        "poster_media": [_record_to_dict(r) for r in poster_media],
        "vision_analysis": _record_to_dict(vision) if vision else None,
        "events": [_record_to_dict(r) for r in events],
        "entities": [_record_to_dict(r) for r in entities],
    }
