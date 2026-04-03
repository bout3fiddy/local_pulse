"""Repository for poster media records."""

from collections.abc import Iterable
from dataclasses import dataclass

import asyncpg

from local_pulse.shared.poster_media_columns import (
    POSTER_MEDIA_INSERT_COLUMNS,
    poster_media_insert_columns_sql,
    poster_media_insert_placeholders_sql,
)


@dataclass(frozen=True)
class PosterMediaInsert:
    poster_id: str
    media_type: str
    storage_path: str
    preview_path: str | None
    sort_order: int
    is_primary: bool
    width: int | None
    height: int | None
    duration_seconds: float | None


def _build_insert_values(item: PosterMediaInsert) -> tuple[object, ...]:
    return tuple(getattr(item, column_name) for column_name in POSTER_MEDIA_INSERT_COLUMNS)


async def insert_poster_media(
    db_pool: asyncpg.Pool,
    items: Iterable[PosterMediaInsert],
    *,
    conn: asyncpg.Connection | None = None,
) -> None:
    """Insert poster media rows into the database."""
    rows = list(items)
    if not rows:
        return

    query = f"""
        INSERT INTO poster_media (
            {poster_media_insert_columns_sql()}
        ) VALUES ({poster_media_insert_placeholders_sql()})
    """

    values = [_build_insert_values(item) for item in rows]

    if conn is None:
        async with db_pool.acquire() as conn_ctx:
            await conn_ctx.executemany(query, values)
        return

    await conn.executemany(query, values)
