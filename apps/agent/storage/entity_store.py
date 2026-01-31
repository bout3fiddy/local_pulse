from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import asyncpg


def _json(value: Any) -> str:
    return json.dumps(value or {}, ensure_ascii=False)


async def replace_entities(
    conn: asyncpg.Connection, *, poster_id: str, entities: list[dict[str, Any]]
) -> None:
    """Replace all entities for a poster (idempotent)."""
    await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)

    if not entities:
        return

    now = datetime.utcnow()

    insert_sql = """
        INSERT INTO entities (
            entity_id,
            poster_id,
            name,
            entity_type,
            confidence,
            importance_score,
            description,
            event_role,
            tags,
            social_media,
            website_metadata,
            spotify,
            soundcloud,
            google_kg,
            wikipedia,
            tavily,
            search_query,
            enrichment_queries,
            consolidation_flags,
            created_at,
            updated_at
        ) VALUES (
            gen_random_uuid(),
            $1,
            $2,
            $3,
            $4,
            $5,
            $6,
            $7,
            $8::text[],
            $9::jsonb,
            $10::jsonb,
            $11::jsonb,
            $12::jsonb,
            $13::jsonb,
            $14::jsonb,
            $15::jsonb,
            $16,
            $17::jsonb,
            $18::jsonb,
            $19,
            $20
        )
    """

    for entity in entities:
        name = str(entity.get("name") or "").strip()
        if not name:
            continue
        entity_type = (
            str(entity.get("entity_type") or entity.get("type") or "unknown").strip().lower()
        )

        confidence = float(entity.get("confidence") or 0.0)
        importance = float(entity.get("importance_score") or entity.get("importance") or 0.0)
        description = entity.get("description")
        event_role = entity.get("event_role")
        tags = entity.get("tags")
        if tags is None:
            tags_list: list[str] = []
        elif isinstance(tags, list):
            tags_list = [str(t) for t in tags if str(t).strip()]
        else:
            tags_list = [str(tags)]

        await conn.execute(
            insert_sql,
            poster_id,
            name,
            entity_type,
            confidence,
            importance,
            description,
            event_role,
            tags_list,
            _json(entity.get("social_media")),
            _json(entity.get("website_metadata")),
            _json(entity.get("spotify")),
            _json(entity.get("soundcloud")),
            _json(entity.get("google_kg")),
            _json(entity.get("wikipedia")),
            _json(entity.get("tavily")),
            entity.get("search_query"),
            _json(entity.get("enrichment_queries")),
            _json(entity.get("consolidation_flags")),
            now,
            now,
        )
