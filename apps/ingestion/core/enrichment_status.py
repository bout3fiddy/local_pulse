"""Shared poster-status query primitives for enrichment trigger and polling."""

from __future__ import annotations

from collections.abc import Mapping

import asyncpg

POSTER_STATUS_QUERY = "SELECT status FROM posters WHERE poster_id = $1 LIMIT 1"
ENRICHMENT_COMPLETION_STATUSES: frozenset[str] = frozenset(
    {"pending_enrichment", "enriched", "compiled"}
)


async def fetch_poster_status(conn: asyncpg.Connection, poster_id: str) -> str | None:
    row = await conn.fetchrow(POSTER_STATUS_QUERY, poster_id)
    if row is None:
        return None

    status = row.get("status") if isinstance(row, Mapping) else row["status"]
    return str(status) if status is not None else None


def is_enrichment_completion_status(status: str | None) -> bool:
    return status in ENRICHMENT_COMPLETION_STATUSES
